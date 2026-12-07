#include <cstdio>
#include <cstdint>
int main() {
  long long _m, _n, _k, _d, _bx, _by, _su, _cap0; double _r0;
  while (scanf("%lld %lld %lld %lld %lld %lld %lf %lld %lld",
               &_m, &_n, &_k, &_d, &_bx, &_by, &_r0, &_su, &_cap0) == 9) {
    int64_t m = _m, n = _n, k = _k, d = _d, bx = _bx, by = _by;
    const float r = (float)_r0;
    const uint32_t SMALL_US = (uint32_t)_su;
    int32_t cap = (int32_t)_cap0;
        // ===== [v2115 · 唯一机制 A] 薄路径单批档：按**成本模型**选核数（`nq` 允许上涨）=====
        //   父包 v2098 只做"nq 不变"这一档（`bstar = ceil(m/nq0)`），理由是"任何 t0 单调性下都 ≥ 0"。
        //   本包把它推到"nq 上涨"的那一档，两个价**全部取自本仓已有读数，不引入新拟合**：
        //     每块价   CB = 114 cycle = (t0(20) − t0(1)) / 19 = (5.090 − 3.547) µs / 19 块
        //                                = 1.543e-6 s × 1.4e9 cycle/s / 19 = 113.7 ⇒ 114
        //     每查询价 CQ = 14 × (as/64) cycle，as = ceil256(ceil64(n))（与 kernel L2381 逐字同式）
        //        `14` = 薄路径每查询折合的 `as` 宽向量 op 条数：DD=3 时 3×`Adds(al)` + 6 条
        //        `tl` 宽 op（÷rem ⇒ 每查询 6·as）+ 1 条 `CompareScalar(as)` + 压实/魔数链摊销；
        //        与 build/w_us4_break/DESIGN.md §3.3 的"每查询 as/64 × 14 op"同源。
        //   ⇒ 目标函数 cost(B) = CB·B + CQ·⌈m/B⌉，B ∈ [1, cap] **全枚举**（cap ≤ 20 ⇒ ≤ 20 次整数运算）。
        //   c1/c7（m=75, n=448 ⇒ as=512 ⇒ CQ=112）上：
        //     B=19（父包）: 114·19 + 112·4  = 2166 + 448 = 2614
        //     B=11        : 1254 + 112·7 = 2038          ← 3% 最优带内**最大**的 B
        //     B=7         :  798 + 112·11 = 2030         ← 绝对最优（带内最小）
        //   ⇒ 模型收益 −(2614−2038) = −576 cycle = −0.41 µs @1.4 GHz / −0.32 µs @1.8 GHz。
        //   **取 3% 带内最大的 B**（11 而不是 7）是对"CQ 被低估"的保守化：CQ 再高 50% 时 B=11 仍是带内最优。
        //   为什么 c2/c8 **一个字节都不动**：它们的 `seg`（bx>1 ∨ by>1）⇒ 走厚路径，每查询价
        //     ≈1240 cycle（`v2093` 的 V→S 结构）≫ CB ⇒ 成本模型的解恒为"B 尽量大"，本式不产生动作；
        //     且多批形状由姊妹包（segRot/v2111）负责，此处主动避开写区重叠。
        //   ⚠️ 预登记反证：c1 ≥ 6.853+0.15 或 c7 ≥ 7.233+0.15（同夜基线 v2102 逐格比）⇒ 模型伪，回滚。
        {
            const bool thin_h = (SMALL_US == 1u) && (bx <= 1) && (by <= 1) && (m > 0) &&
                                (m <= 511) && (n >= 64) && (n <= 2048) &&
                                (k > 0) && (k <= 64) && ((k & 7) == 0) &&
                                ((d == 2) || (d == 3)) && (r > 0.0f) &&
                                (r * r <= 3.402823466e38f) && (cap > 1);
            if (thin_h) {
                const int64_t al_h = ((n + 63) / 64) * 64;
                const int64_t as_h = ((al_h + 255) / 256) * 256;
                const int64_t cq_h = 14 * (as_h / 64);
                int64_t bestC = 0;
                int64_t bestB = 1;
                for (int64_t B = 1; B <= (int64_t)cap; ++B) {
                    const int64_t nqB = (m + B - 1) / B;
                    const int64_t cB  = 114 * B + cq_h * nqB;
                    if ((B == 1) || (cB < bestC)) { bestC = cB; bestB = B; }
                }
                int64_t bopt = bestB;
                for (int64_t B = (int64_t)cap; B >= bestB; --B) {
                    const int64_t nqB = (m + B - 1) / B;
                    const int64_t cB  = 114 * B + cq_h * nqB;
                    if (cB * 100 <= bestC * 103) { bopt = B; break; }
                }
                //   "nq+1"：kernel 入口闸对 k%8==0 判的是 maxNq * kpad0 <= 1024，
                //   而 maxNq = ceil(m/bn) + qa、qa = 1（k%8==0 时）⇒ 本处按**同式**写 (nq+1)*k，
                //   否则 k=64 的边界形状会被 kernel 判 okEnt=false 白退回厚路径（语义不错、只是不提速）。
                while (bopt < (int64_t)cap) {
                    const int64_t nqB = (m + bopt - 1) / bopt;
                    if ((nqB <= 16) && ((nqB + 1) * k <= 1024)) { break; }
                    bopt += 1;
                }
                const int64_t nqB  = (m + bopt - 1) / bopt;
                const int64_t capC = (int64_t)cap;
                const int64_t nqC  = (m + capC - 1) / capC;
                const int64_t curC = 114 * capC + cq_h * nqC;
                const int64_t newC = 114 * bopt + cq_h * nqB;
                if ((bopt < capC) && (nqB <= 16) && ((nqB + 1) * k <= 1024) &&
                    ((curC - newC) >= 100)) {
                    cap = (int32_t)bopt;
                }
            }
        }
    printf("%lld %d%c", _m, cap, 10);
  }
  return 0;
}