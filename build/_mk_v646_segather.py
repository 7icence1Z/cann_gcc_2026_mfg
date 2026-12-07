# -*- coding: utf-8 -*-
"""v646-segather：分段压实（只压有命中的 64 lane 段）。

依据（全是判题机读数，不是模型）：
  · v637-gmfloor：算术链在 µs 格 ≈0 ⇒ 算术不是价；
  · v645-nbdispatch：NB 翻倍（chunk 数减半）在 c4/c5 只换 1.1~1.3% ⇒ **每次调用的固定开销不是瓶颈**；
  ⇒ 剩下的价只能是**逐 lane** 的 `GatherMask` 压实 + 逐命中取出，而它的 lane 数 = 每 (查询, chunk) 的 `al`。
唯一变量：把这一次 `GatherMask(al)` 换成「先出 32 个 64 段门 → 只对非空段做 GatherMask(64)」。
扫描序 / 掩码序 / first-K 截断一律不变（段升序、段内掩码序）。
"""
import io, hashlib, shutil, os

SRC = r"ops\radius\v639-duptail"
DST = r"ops\radius\v646-segather"
if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
os.remove(os.path.join(DST, "NOTES.md"))
K = os.path.join(DST, r"op_kernel\radius.cpp")

kb = io.open(K, "rb").read()
assert hashlib.md5(kb).hexdigest().upper() == "148948B55F0B883E26BCDBD7E89A7F83"
s = io.open(K, encoding="utf-8", newline="").read()
assert "\r" not in s

# ---------- ① 加 gg 缓冲（复用 oIX 这个 v427 之后已无消费者的空槽，布局零位移）----------
DECL_OLD = "    LocalTensor<float>    tt  (TPosition::VECCALC, oTT,  (uint32_t)NB);\n"
assert s.count(DECL_OLD) == 1
DECL_NEW = DECL_OLD + (
    "    // [v646] 分段门：每 64 lane 一个 max（≤64 个 float = 256 B），复用 `oIX` 空槽（v427 后无消费者）\n"
    "    LocalTensor<float>    gg  (TPosition::VECCALC, oIX,  64u);\n")
s = s.replace(DECL_OLD, DECL_NEW)

# ---------- ② 替换压实段 ----------
START = "                CompareScalar(mk8, d2, a.r2, CMPMODE::LE, al);\n"
ENDMK = "                qct.SetValue((uint32_t)q, (uint32_t)cntq);\n"
i = s.index(START)
j = s.index(ENDMK, i)
assert 1000 < (j - i) < 6000, j - i

NEW = """                // ===== [v646 · 本发唯一变量] 分段压实：只压「有命中的 64 段」=====
                //   基线对每个 (查询, chunk) 拿整段 `al`（≤2048）lane 做一次 GatherMask。v645 已证明
                //   「每次调用的固定开销」不是价（NB 翻倍只换 1.1~1.3%）⇒ 价是**逐 lane** 的 ⇒ 只能砍 lane 数。
                //   门：tt = r2 - d2（命中 ⇔ tt >= 0），对 tt 做每 64 lane 的 WholeReduceMax；
                //   真机同形先例 = 本仓 v110-vec（8/8 Pass）：`uint64_t m64[2]={~0ull,0ull};
                //   WholeReduceMax(gg, tt, m64, rep, 1, 1, 8)`，结果落 gg[r*8]。
                //   空段直接跳过 ⇒ 被压实的 lane 从 `al` 降到 64×非空段数；命中稀疏时省得多。
                Muls(tt, d2, (float)-1.0f, al);
                Adds(tt, tt, a.r2, al);                 // tt = r2 - d2
                PipeBarrier<PIPE_V>();                  // tt 写完 → 规约读 tt
                const int32_t nseg = (int32_t)(al >> 6);
                uint64_t m64[2] = { ~0ull, 0ull };
                WholeReduceMax(gg, tt, m64, nseg, 1, 1, 8);
                SetFlag<HardEvent::V_S>(0);             // 规约落 UB → 标量读（v110-vec 同位同形）
                WaitFlag<HardEvent::V_S>(0);
                int64_t cntq = (int64_t)qct.GetValue((uint32_t)q);
                // 安全边：`Adds` 的舍入可能把贴边命中压到 0 以下 ⇒ 只有段内最大**明显**小于 0 才跳段，
                //   保证分段实现取到的命中集合是基线命中集合的**超集**中的精确子集（不会漏点）。
                const float gneg = -(1e-3f * (a.r2 + 1.0f));
                for (int32_t s = 0; s < nseg && cntq < kk; ++s) {
                    if (gg.GetValue((uint32_t)(s * 8)) < gneg) { continue; }   // 该 64 段整段无命中
                    // 段视图：d2 与字节偏移表 ix 各偏移 s*64 元素（不新增 UB 槽，布局零位移）
                    LocalTensor<float>    dseg(TPosition::VECCALC, (uint32_t)(oD2  + (uint32_t)(s * 64) * 4u), 64u);
                    LocalTensor<uint32_t> ixseg(TPosition::VECCALC, (uint32_t)(oIXB + (uint32_t)(s * 64) * 4u), 64u);
                    PipeBarrier<PIPE_V>();
                    CompareScalar(mk8, dseg, a.r2, CMPMODE::LE, 64);           // 段内判据与基线逐位相同
                    PipeBarrier<PIPE_V>();                  // CompareScalar 写掩码 → GatherMask 读掩码
                    uint64_t selv = 0;
                    GatherMask(sel, ixseg.ReinterpretCast<int32_t>(), mk8.ReinterpretCast<uint32_t>(), true, 64,
                               {1, 1, 0, 0}, selv);
                    PipeBarrier<PIPE_ALL>();                // V(GatherMask) 写完 → 标量读 sel
                    int64_t nh = (int64_t)selv;
                    if (nh > 64) { nh = 64; }               // 防御：出参异常时不许越读 UB
                    for (int64_t r = 0; r < nh && cntq < kk; ++r) {
                        // sel[r] = ix[s*64 + 第 r 个命中] = (s*64 + hit)*(DD*4) ⇒ 除以 DD*4 还原块内下标
                        const int64_t g = nbase + (int64_t)(sel.GetValue((uint32_t)r) / (int32_t)(DD * 4));
                        // [v350 · E] ignore_same_index = 取出时逐槽跳过
                        if (!(a.ignSame && g == qbase + q)) {
                            RadiusPut2(sk, a, (qbase + q) * kk + cntq, qbase + q, g, a0, b0, a1, b1);
                            ++cntq;
                        }
                    }
                }
"""
s = s[:i] + NEW + s[j:]
assert s.count("v646 · 本发唯一变量") == 1
assert s.count("WholeReduceMax(gg, tt, m64, nseg, 1, 1, 8)") == 1
assert not [c for c in s if ord(c) < 0x20 and c not in "\n\t"]
io.open(K, "w", encoding="utf-8", newline="").write(s)
nb = io.open(K, "rb").read()
print("new md5 =", hashlib.md5(nb).hexdigest().upper(), len(nb), "B (+%d B)" % (len(nb) - len(kb)))
