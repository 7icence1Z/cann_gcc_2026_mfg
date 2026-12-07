# -*- coding: utf-8 -*-
"""v772-qrowhoist: 把每命中重算的 int64 行基址 / 运行时常量判据提到命中循环外。

唯一变量（一个机制）：三条写点热循环里的
  · `(qbase + q) * kk`        —— 每命中一次 int64 乘（grid 臂两处）
  · `i * a.k`                 —— 每命中一次 int64 乘（cells 臂 RadiusCellExact）
  · `a.ignSame && ...`        —— 每命中一次运行时常量判据（三处）
外提成循环不变量，并把 `ignSame` 拆成两支特化循环。语义逐位等价（判据、次序、槽位全不动）。

为什么不是已闭方向：不是造表向量化 / blockDim / 屏障 / 写端攒批 / FMA / fp16 打包 / AABB 预筛，
是 §0.5 第 5 条"纯删已执行指令"那一类（v648 的体例）；不改任何 API、不加任何 UB 槽位、不改排布。
"""
import hashlib
import pathlib
import shutil
import sys

SRC = pathlib.Path("ops/radius/v735-qcells-ncby-n")
DST = pathlib.Path("ops/radius/v772-qrowhoist")

if DST.exists():
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)

kp = DST / "op_kernel/radius.cpp"
raw = kp.read_bytes()
assert b"\r\n" not in raw, "src has CRLF"
lines = raw.decode("utf-8").split("\n")


def show(n):
    return lines[n - 1]


# ---- 前置断言：行号与内容必须对得上（基线 md5 已核）----
assert "(qbase + q) * kk + cntq" in show(1312), show(1312)
assert "for (int64_t r = 0; r < nh && cntq < kk; ++r)" in show(1307), show(1307)
assert "for (int64_t r = 0; r < nh && cntq < kk; ++r)" in show(1335), show(1335)
assert "(qbase + q) * kk + cntq" in show(1338), show(1338)
assert "auto ids = u.hits.ReinterpretCast<float>();" in show(2052), show(2052)
assert "a.o0[i*a.k+count] = i;" in show(2056), show(2056)
assert "int64_t slot=(epoch+u.rows.GetValue(first+q))*a.k;" in show(2124), show(2124)
assert "const float yy2 = (DD == 3) ? qy2.GetValue((uint32_t)q) : 0.0f;" in show(1267), show(1267)

A1 = """
                // [v772 · 本包唯一变量] 行基址/查询号提到命中循环外：原来**每命中**都要重算
                //   `(qbase + q) * kk`（一次 int64 乘）和 `qbase + q`；只把这两项提出来，其余逐字不动。
                const int64_t qi   = qbase + q;
                const int64_t qrow = qi * kk;"""

SPLIT_A = """                    if (a.ignSame) {
                        for (int64_t r = 0; r < nh && cntq < kk; ++r) {
                            const int64_t g = nbase + (int64_t)(sel.GetValue((uint32_t)r) / (int32_t)(DD * 4));
                            if (g == qi) { continue; }
                            RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1);
                            ++cntq;
                        }
                    } else {
                        for (int64_t r = 0; r < nh && cntq < kk; ++r) {
                            const int64_t g = nbase + (int64_t)(sel.GetValue((uint32_t)r) / (int32_t)(DD * 4));
                            RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1);
                            ++cntq;
                        }
                    }"""

SPLIT_B = """                        if (a.ignSame) {
                            for (int64_t r = 0; r < nh && cntq < kk; ++r) {
                                const int64_t g = nbase + (int64_t)(sel.GetValue((uint32_t)r) / (int32_t)(DD * 4));
                                if (g == qi) { continue; }
                                RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1);
                                ++cntq;
                            }
                        } else {
                            for (int64_t r = 0; r < nh && cntq < kk; ++r) {
                                const int64_t g = nbase + (int64_t)(sel.GetValue((uint32_t)r) / (int32_t)(DD * 4));
                                RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1);
                                ++cntq;
                            }
                        }"""

EXACT = """        auto ids = u.hits.ReinterpretCast<float>();
        // [v772] 行基址提出命中循环（原来每命中重算一次 `i*a.k`），自剔除判据也外提成两支特化循环。
        const int64_t row = i * a.k;
        if (a.ignSame) {
            for (int j=0; j<(int)nh && count<a.k; ++j) {
                int id = (int)ids.GetValue(j);
                if (id<0 || id==i) { continue; }
                a.o0[row+count] = i;
                a.o1[row+count] = id;
                ++count;
            }
        } else {
            for (int j=0; j<(int)nh && count<a.k; ++j) {
                int id = (int)ids.GetValue(j);
                if (id<0) { continue; }
                a.o0[row+count] = i;
                a.o1[row+count] = id;
                ++count;
            }
        }"""

TAIL = """    for (int q=0; q<nq; ++q) {
        // [v772] 查询号只取一次（原来 `u.rows.GetValue` 在同一个循环头里算了两次）
        const int64_t qi=(epoch+u.rows.GetValue(first+q));
        const int64_t slot=qi*a.k;
        for (int64_t j=u.counts.GetValue(q); j<a.k; ++j) { a.o0[slot+j]=-1; a.o1[slot+j]=-1; }
    }"""

# 从后往前替换（1-based 闭区间 → 0-based 切片）
edits = [
    (2123, 2126, TAIL),
    (2052, 2059, EXACT),
    (1335, 1341, SPLIT_B),
    (1307, 1315, SPLIT_A),
    (1268, 1267, A1),      # 纯插入：1268 > 1267 ⇒ 切片 [1267:1267]
]
for lo, hi, text in edits:
    assert 0 <= lo - 1 <= len(lines)
    lines[lo - 1:hi] = text.split("\n")

out = "\n".join(lines)
assert "\r\n" not in out
kp.write_bytes(out.encode("utf-8"))

new = kp.read_bytes()
print("kernel bytes: %d -> %d (%+d)" % (len(raw), len(new), len(new) - len(raw)))
print("kernel lines: %d -> %d" % (raw.count(b"\n"), new.count(b"\n")))
print("kernel md5  :", hashlib.md5(new).hexdigest().upper())
for f in ("op_host/radius.cpp", "op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h"):
    p = DST / f
    assert p.read_bytes() == (SRC / f).read_bytes(), f
    print("unchanged   :", f)
print("CRLF count  :", new.count(b"\r\n"))

notes = """# v772-qrowhoist

- **血统**：`v735-qcells-ncby-n`（纪录包；内核 md5 `DEDA94B5A45279914314F687E144A922`，160 736 B）。
  本包只改 `op_kernel/radius.cpp`，其余三个文件逐字节不动（脚本已 assert）。
- **唯一变量（一个机制）**：把写点热循环里的**循环不变量**提到循环外，并把运行时常量判据拆成两支特化循环：
  1. grid 臂 `RadiusGridScan` 两处命中循环（非分段 / 分段）：`(qbase + q) * kk` 原来是**每命中一次 int64 乘**，
     外提为 `qrow = qi * kk`；`a.ignSame && g == qbase + q` 改为先判 `a.ignSame` 再进单判 `g == qi` 的循环。
  2. cells 臂 `RadiusCellExact`：`a.o0[i*a.k+count]` 里的 `i*a.k` 原来每命中一次 int64 乘，外提为 `row`；
     自剔除同样拆两支。
  3. cells 臂尾部回填：`(epoch+u.rows.GetValue(first+q))*a.k` 原来同一个查询号取两次 V→S，改为取一次。
- **为什么不是已闭方向**：不碰造表/blockDim/屏障/写端攒批/FMA/fp16 打包/AABB 预筛，不新增 UB 槽、
  不改 UB 排布（§5.5 的体积税来源是排布整体移位，本包零新增槽）、不新增 API 调用。属 §0.5 第 5 条
  「纯删已执行指令」那一类（v648 就是靠 −27 B 成为 µs 峰）。
- **语义**：判据集合、次序、槽位、(-1,-1) 语义逐位不动 ⇒ 期望 8/8 Pass、precision 全 1。
- **预期（[UNVERIFIED]，本机无 NPU）**：每命中省 5~9 cycle（int64 乘 + 分支 + 地址重算）。
  按 c4 `64 命中 × 350 查询/核`、c5 `64 × ~127`、c6 `32 × ~400`、c1 `32 × 3.75` 估：
  c4 −70~120 µs、c5 −30~50、c6 −30~60、µs 四格 −0.1~0.3 µs ⇒ 均分 **+0.6~1.2**。
- **预登记判据**：8/8 Pass 且 precision 全 1；c4/c5/c6 任一格 ≥ −5% 即算兑现一半；
  µs 四格不许变慢 >2%（这是体积税的红线，本包不新增槽，理应不动）。
- **反证条件**：任一格变慢 ≥3%（说明「纯删指令」前提在这条路径上不成立）⇒ 回滚 v735，不叠加修。
- **sid**：见 `build/shotlog.tsv` 对应行（发炮后回填，不得借用他包 sid）。
"""
(DST / "NOTES.md").write_text(notes, encoding="utf-8", newline="\n")
print("wrote", DST / "NOTES.md")
