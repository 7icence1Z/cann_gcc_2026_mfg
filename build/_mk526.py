# -*- coding: utf-8 -*-
"""v526-surowner：把「本核完整拥有该 chunk」这个已知条件从**每条命中 4 次比较**降成**每 chunk 一次**。

来源 ops/radius/v511-f2cast。唯一变量（3 处，同一个语义恒等式）：
  ① 新增 `RadiusPut2Own`（无归属比较的直写版；burst 分支逐字保留）；
  ② chunk 头算一次 `sure` = 与 `bs` 里那四条区间包含**逐字相同的表达式**；
  ③ `RadiusGridScan` 里仅有的两个写点（命中 L1280、空槽填充 L1297）改成 `sure ? 直写 : 原路`。

为什么等价：`RadiusPut` 只在 `s ∈ [a0,b0)` 时写 o0、`s ∈ [a1,b1)` 时写 o1；
而这两个写点的 `s` 恒在 `[sbase, sbase+nslot)`（命中：`q<nq ∧ cntq<kk`；空槽：`q<nq ∧ c<kk`）。
`sure` 为真 ⇔ 该区间被 [a0,b0) 与 [a1,b1) 双双包住 ⇒ 两条条件恒真 ⇒ 去掉判断后**写的地址与值完全相同**。
sure 为假 ⇒ 逐字走原函数（fail-closed）。

预估：每条命中/每个空槽省 4 次 int64 比较 + 2 个分支 ≈ 4~8 cycle。
c3/c4/c5（K≥64，每查询 64 个槽）⇒ 每查询 256~512 cycle，约占单查询成本 1400 的 18~36% 的一半。
判据：c3 ≤ 70.0 µs（−8%）或 c4 ≤ 1290 µs（−4%）⇒ 机制成立，扩到 `RadiusRunRange` 其它写点；否则关线。
"""
import hashlib
import io
import os
import shutil

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(REPO, "ops", "radius", "v511-f2cast")
DST = os.path.join(REPO, "ops", "radius", "v526-surowner")

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
for junk in ("NOTES.md",):
    p = os.path.join(DST, junk)
    if os.path.exists(p):
        os.remove(p)

KP = os.path.join(DST, "op_kernel", "radius.cpp")
s = io.open(KP, encoding="utf-8").read()
n0 = len(s)


def sub1(old, new, why):
    global s
    assert s.count(old) == 1, (why, s.count(old))
    s = s.replace(old, new, 1)


# ---------------- ① 直写版
A1 = """// [v361] `FP16` 是编译期常量：块载入那一段按它二选一，其余逐字同 fp32 版。"""
B1 = """// [v526 · 本包唯一变量] 本核**完整拥有**该 chunk 槽区间时的直写版。
//   与 RadiusPut 的差别只有一个：不再逐槽比较归属。前提由调用点的 `sure` 门控保证，
//   条件与 `bs` 里那四条区间包含**逐字相同** ⇒ 写的地址与值与原路完全相同（不是"更宽松"，是"证明恒真"）。
template <typename ARGS>
__aicore__ inline void RadiusPut2Own(RadiusGridSink &sk, const ARGS &a, int64_t s, int64_t vi, int64_t vj) {
    if (sk.burst) {
        sk.Put(s, vi, vj);
        return;
    }
    a.o0[s] = vi;
    a.o1[s] = vj;
}

// [v361] `FP16` 是编译期常量：块载入那一段按它二选一，其余逐字同 fp32 版。"""
sub1(A1, B1, "own")

# ---------------- ② sure
A2 = """        RadiusGridSink sk;
        sk.u0 = LocalTensor<int64_t>(TPosition::VECCALC, oW0, (uint32_t)WSLOT);"""
B2 = """        // [v526] 本 chunk 的槽区间是否被本核完整拥有 —— 表达式与 bs 里那四条逐字相同。
        //   为真时下面两个写点可以跳过归属比较（写地址与值不变）。
        const bool sure = (a0 <= sbase) && (b0 >= sbase + nslot) &&
                          (a1 <= sbase) && (b1 >= sbase + nslot);
        RadiusGridSink sk;
        sk.u0 = LocalTensor<int64_t>(TPosition::VECCALC, oW0, (uint32_t)WSLOT);"""
sub1(A2, B2, "sure")

# ---------------- ③ 两个写点
A3 = """                        RadiusPut2(sk, a, (qbase + q) * kk + cntq, qbase + q, g, a0, b0, a1, b1);"""
B3 = """                        if (sure) {
                            RadiusPut2Own(sk, a, (qbase + q) * kk + cntq, qbase + q, g);
                        } else {
                            RadiusPut2(sk, a, (qbase + q) * kk + cntq, qbase + q, g, a0, b0, a1, b1);
                        }"""
sub1(A3, B3, "hit")

A4 = """            const int64_t cs = (int64_t)qct.GetValue((uint32_t)q);
            for (int64_t c = cs; c < kk; ++c) {
                RadiusPut2(sk, a, i * kk + c, -1, -1, a0, b0, a1, b1);"""
B4 = """            const int64_t cs = (int64_t)qct.GetValue((uint32_t)q);
            for (int64_t c = cs; c < kk; ++c) {
                if (sure) {
                    RadiusPut2Own(sk, a, i * kk + c, -1, -1);
                } else {
                    RadiusPut2(sk, a, i * kk + c, -1, -1, a0, b0, a1, b1);
                }"""
sub1(A4, B4, "empty")

io.open(KP, "w", encoding="utf-8", newline="").write(s)
print("kernel %d -> %d B" % (n0, len(s)))
print("md5", hashlib.md5(open(KP, "rb").read()).hexdigest().upper())
