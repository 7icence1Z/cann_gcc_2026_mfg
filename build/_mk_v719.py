# -*- coding: utf-8 -*-
"""建 v719-tabdouble：把等差数列表从「224~1024 次标量 SetValue」改成「64 项标量 + Adds 倍增」。

唯一变量：`RadiusGridScan` 里那张字节偏移表 `ix[e] = e*(DD*4)` 的**造法**（数值不变）。
"""
import io, os, shutil, hashlib

SRC = r"ops\radius\v648-finegate"
DST = r"ops\radius\v719-tabdouble"

OLD = """        const uint32_t st = (uint32_t)(DD * 4);
        uint32_t e = 0;
        for (; e + 1u < ntab; e += 2u) {
            const uint64_t lo = (uint64_t)(e * st);
            const uint64_t hi = (uint64_t)((e + 1u) * st);
            ix64.SetValue(e >> 1, (int64_t)((hi << 32) | lo));
        }
        if (e < ntab) { ix.SetValue(e, e * st); }
"""

NEW = """        // ===== [v719 · 本包唯一变量] 等差表**倍增**造：64 项标量 + `Adds` 翻倍 =====
        // 为什么：这张表是 `ix[e] = e*(DD*4)`，**公差恒等于 `DD*4`** ⇒ 前半段整体加一个常量就是后半段。
        //   `Adds(dst, src, s, n)` 一条指令完成「复制 + 平移」⇒ 从 64 项翻到 2048 项只要 5 条指令。
        // 销量：ntab=448（c1/c7 档）224 -> 32 次标量写；ntab=2048（ms 档）1024 -> 32 次。
        //   按 4.9 ns/次 ⇒ 省 0.94 µs（µs 四格）/ 4.9 µs（ms 三格，占比 0.4~1.2%）。
        // 风险（这就是本炮要测的）：`Adds` 在本仓只跑过 fp32（L312/314/318/325 的 `-y0`/`a.r2`），
        //   **int32 版本真机从未执行**；而 int32 向量算术已 4/4 RE（`Muls`/`Cast`/`ArithProgression`/`CreateVecIndex`）。
        //   若 int32 `Adds` 也 RE ⇒ 这是第 5 次，且"造表向量化"整族彻底关闭（预登记判据见 NOTES）。
        // 正确性：倍增后 ix[e] == e*st 逐项成立（归纳：源段已正确 ⇒ 目标段 = 源段 + L*st = (e+L)*st）；
        //   复制长度 m8 = m & ~7 恒为 8 的倍数（= 32 B 整），**不越过 ntab**；余数 m-m8 <= 7 项用标量补。
        {
            const uint32_t st = (uint32_t)(DD * 4);
            uint32_t base = (uint32_t)((ntab < 64u) ? ntab : 64u);
            uint32_t e = 0;
            for (; e + 1u < base; e += 2u) {
                const uint64_t lo = (uint64_t)(e * st);
                const uint64_t hi = (uint64_t)((e + 1u) * st);
                ix64.SetValue(e >> 1, (int64_t)((hi << 32) | lo));
            }
            if (e < base) { ix.SetValue(e, e * st); }
            PipeBarrier<PIPE_V>();
            uint32_t L = base;
            while (L < ntab) {
                uint32_t m = (uint32_t)(ntab - L);
                if (m > L) { m = L; }
                const uint32_t m8 = (uint32_t)(m & ~7u);
                if (m8) {
                    Adds(ix[(uint32_t)L], ix[(uint32_t)0], (int32_t)(L * st), m8);
                    PipeBarrier<PIPE_V>();
                }
                for (uint32_t t = (uint32_t)(L + m8); t < (uint32_t)(L + m); ++t) {
                    ix.SetValue(t, t * st);
                }
                L = (uint32_t)(L + m);
            }
        }
"""

files = ["op_kernel/radius.cpp", "op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h", "op_host/radius.cpp"]
if os.path.isdir(DST):
    raise SystemExit("目标目录已存在，拒绝覆盖：" + DST)
os.makedirs(DST)
for f in files:
    s = os.path.join(SRC, f)
    d = os.path.join(DST, f)
    os.makedirs(os.path.dirname(d), exist_ok=True)
    shutil.copyfile(s, d)

p = os.path.join(DST, "op_kernel/radius.cpp")
txt = io.open(p, encoding="utf-8", newline="").read()
assert "\r\n" not in txt, "源包有 CRLF"
assert txt.count(OLD) == 1, "锚点命中 %d 次" % txt.count(OLD)
txt = txt.replace(OLD, NEW)
io.open(p, "w", encoding="utf-8", newline="").write(txt)

b = io.open(p, "rb").read()
assert b"\r\n" not in b, "产出了 CRLF"
print("md5  =", hashlib.md5(b).hexdigest().upper())
print("字节 =", len(b), "(v648 = 145732, Δ=%+d)" % (len(b) - 145732))
