#include <cstdio>
#include <cstdint>
namespace ge { enum DataType { DT_FLOAT = 0, DT_FLOAT16 = 1 }; }

static int cap_of_v2116(int64_t m, int64_t n, int64_t k, int64_t d,
                          int64_t bx, int64_t by, float r,
                          uint32_t SMALL_US, ge::DataType dtype_x,
                          bool wide_axis, int32_t bdim) {
    const int32_t block_dim = bdim;
    (void)dtype_x; (void)wide_axis; (void)SMALL_US;

        // ===== [v2093 · L1] µs 四格的 cap：常数 20 → min(20, ceil(m/2)) =====
        //   判题机 t(B) = t0(B) + prep + ceil(m/B)·body，每块 ≈ 0.363 µs（AGENTS §0.5-2）
        //   ⇒ 只要 ceil(m/B) 不变，少开块就是纯赚。c2/c8 的 m=28：
        //     B=20 ⇒ ceil(28/20)=2；B=14 ⇒ ceil(28/14)=2 ⇒ 省 6 块 ≈ 2.18 µs，机身一档不增。
        //   c1/c7 的 m=75：ceil(75/2)=38 ⇒ min(20,38)=20 ⇒ 一个字节都不变。
        //   代价面只在 m<=20（ceil(m/B) 由 1 变 2）；边界用例 m=1/2/3/19/20/21 由门禁覆盖。
        int32_t cap = wide_axis ? block_dim : 20;
        if (!wide_axis) {
            const int64_t halfm = ((m > 0) ? (m + 1) : 1) / 2;   // = ceil(m/2)，m=0 保 1
            cap = (halfm < 20) ? (int32_t)halfm : 20;
            if (cap < 1) { cap = 1; }
            // ===== [v2098 · µs 四格降 B] `cap` → **保持每核查询数不变**的最小核数 =====
            //   只有一条判据、一个式子，与 kernel 的 `q0 = m*bid/bn`、`q1 = m*(bid+1)/bn` 同构：
            //     nq0 = ceil(m / cap)      父包每核查询数（v2093-L1 之后 cap = min(20, ceil(m/2))）
            //     B*  = ceil(m / nq0)      ⇒ ceil(m / B*) == nq0 **恒等**
            //   ⇒ 每核**做的活一条都不多**（同一批 q0/q1、同一 `Tb` 分批、同一落盘），只是少发几块，
            //     白拿 `t0(cap) − t0(B*)`。`m = 75`：nq0 = 4 ⇒ B* = 19（−1 块）；`m = 41`：nq0 = 3
            //     ⇒ B* = 14（−6 块）；`m <= 40`：cap = ceil(m/2) ⇒ B* == cap（不动）。
            //   ⚠️ 判题机 `t0` 只有三点（`t0(1)=3.547` / `t0(20)=5.090` / `t0(40)=12.357`），
            //     1→20 的线性插值 0.0812 µs/块是**模型**，20→40 的 0.363 不能下推到 20 以下
            //     ⇒ 本包**只做**"nq 不变"这一档（任何 t0 单调性下都 ≥ 0）；"nq+1 换更多块"
            //     （m=75 ⇒ B=15，模型 −0.18 µs）留作下一发单变量，不在本包混进来。
            if ((m > 0) && (cap > 0)) {
                const int64_t nq0  = (m + cap - 1) / cap;      // = ceil(m/cap)
                const int64_t bstar = (m + nq0 - 1) / nq0;     // = ceil(m/nq0) ⇒ ceil(m/bstar) == nq0
                if ((bstar > 0) && (bstar < (int64_t)cap)) { cap = (int32_t)bstar; }
            }
        }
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
    return (cap < block_dim) ? cap : block_dim;
}

static int cap_of_v2119(int64_t m, int64_t n, int64_t k, int64_t d,
                          int64_t bx, int64_t by, float r,
                          uint32_t SMALL_US, ge::DataType dtype_x,
                          bool wide_axis, int32_t bdim) {
    const int32_t block_dim = bdim;
    (void)dtype_x; (void)wide_axis; (void)SMALL_US;

        // ===== [v2093 · L1] µs 四格的 cap：常数 20 → min(20, ceil(m/2)) =====
        //   判题机 t(B) = t0(B) + prep + ceil(m/B)·body，每块 ≈ 0.363 µs（AGENTS §0.5-2）
        //   ⇒ 只要 ceil(m/B) 不变，少开块就是纯赚。c2/c8 的 m=28：
        //     B=20 ⇒ ceil(28/20)=2；B=14 ⇒ ceil(28/14)=2 ⇒ 省 6 块 ≈ 2.18 µs，机身一档不增。
        //   c1/c7 的 m=75：ceil(75/2)=38 ⇒ min(20,38)=20 ⇒ 一个字节都不变。
        //   代价面只在 m<=20（ceil(m/B) 由 1 变 2）；边界用例 m=1/2/3/19/20/21 由门禁覆盖。
        int32_t cap = wide_axis ? block_dim : 20;
        if (!wide_axis) {
            const int64_t halfm = ((m > 0) ? (m + 1) : 1) / 2;   // = ceil(m/2)，m=0 保 1
            cap = (halfm < 20) ? (int32_t)halfm : 20;
            if (cap < 1) { cap = 1; }
            // ===== [v2098 · µs 四格降 B] `cap` → **保持每核查询数不变**的最小核数 =====
            //   只有一条判据、一个式子，与 kernel 的 `q0 = m*bid/bn`、`q1 = m*(bid+1)/bn` 同构：
            //     nq0 = ceil(m / cap)      父包每核查询数（v2093-L1 之后 cap = min(20, ceil(m/2))）
            //     B*  = ceil(m / nq0)      ⇒ ceil(m / B*) == nq0 **恒等**
            //   ⇒ 每核**做的活一条都不多**（同一批 q0/q1、同一 `Tb` 分批、同一落盘），只是少发几块，
            //     白拿 `t0(cap) − t0(B*)`。`m = 75`：nq0 = 4 ⇒ B* = 19（−1 块）；`m = 41`：nq0 = 3
            //     ⇒ B* = 14（−6 块）；`m <= 40`：cap = ceil(m/2) ⇒ B* == cap（不动）。
            //   ⚠️ 判题机 `t0` 只有三点（`t0(1)=3.547` / `t0(20)=5.090` / `t0(40)=12.357`），
            //     1→20 的线性插值 0.0812 µs/块是**模型**，20→40 的 0.363 不能下推到 20 以下
            //     ⇒ 本包**只做**"nq 不变"这一档（任何 t0 单调性下都 ≥ 0）；"nq+1 换更多块"
            //     （m=75 ⇒ B=15，模型 −0.18 µs）留作下一发单变量，不在本包混进来。
            if ((m > 0) && (cap > 0)) {
                const int64_t nq0  = (m + cap - 1) / cap;      // = ceil(m/cap)
                const int64_t bstar = (m + nq0 - 1) / nq0;     // = ceil(m/nq0) ⇒ ceil(m/bstar) == nq0
                if ((bstar > 0) && (bstar < (int64_t)cap)) { cap = (int32_t)bstar; }
            }
        }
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
            // ===== [v2119 · 唯一变量] 同一条成本模型**扩大适用形状集**（价：CB / CQ 一字未动）=====
            //   父包（v2115）只让"单批 ∧ 单 y 批"（c1/c7）解这条模型，理由写在上一条注释里：
            //   c2/c8 走厚路径、每查询价 ≈1240 cycle ≫ CB ⇒ 模型解恒为"B 尽量大"，本式不产生动作。
            //   **那个前提在本行被撤回，不是被推翻**：血统里的 v2111 已经把 c2（`bx>1 ∧ D=2 ∧ !fp16`）
            //   放进了薄路径 ⇒ 它的每查询价与 c1/c7 同量级，于是 CB/CQ 的交点重新落回 B ≈ 4~9。
            //   ⇒ 唯一变量 = `thin_h` 的形状集；两个价（CB = 114 cycle/块、CQ = 14·as/64 cycle/查询）
            //     与 3% 带、bopt 取带内最大 B 的规则全部逐字继承，一 byte 未改。
            //   ⚠️ 加宽集与 kernel 入口**逐条同形**，一条不多（宁可不动，绝不把厚路径形状也降 B）：
            //     kernel L5384 `fastOK` = `(tvBx==1) || segB`；L5383 `segB` =
            //       `tvBx>1 && tvD==2 && tvFp16==0 && tvBy>=1`
            //       ⇒ 本行 `(bx<=1) || (bx>=2 && bx<=64 && by>=1 && d==2 && !fp16)`
            //     `bx<=64` 是 `RadiusSmallDirect` 里 `multiB` 支自己的闸（超了就 fail-closed 回厚路径）。
            //     kernel L5423 `nq<=16 && nq*k<=1024`（L5415 `maxNq*kpad0<=1024` 是 k%8!=0 支）
            //       ⇒ 加宽支要求**当前 cap 下**就满足：否则该形状本来就进不了薄路，降 B 是纯亏。
            const bool thin0 = (SMALL_US == 1u) && (bx <= 1) && (by <= 1) && (m > 0) &&
                               (m <= 511) && (n >= 64) && (n <= 2048) &&
                               (k > 0) && (k <= 64) && ((k & 7) == 0) &&
                               ((d == 2) || (d == 3)) && (r > 0.0f) &&
                               (r * r <= 3.402823466e38f) && (cap > 1);
            const bool thin1 = (SMALL_US == 1u) && (m > 0) &&
                               (m <= 511) && (n >= 64) && (n <= 2048) &&
                               (k > 0) && (k <= 64) && ((k & 7) == 0) &&
                               ((d == 2) || (d == 3)) && (r > 0.0f) &&
                               (r * r <= 3.402823466e38f) && (cap > 1) &&
                               ((bx <= 1) || ((bx >= 2) && (bx <= 64) && (by >= 1) &&
                                              (d == 2) && (dtype_x != ge::DT_FLOAT16))) &&
                               (((m + (int64_t)cap - 1) / (int64_t)cap) <= 16) &&
                               ((((m + (int64_t)cap - 1) / (int64_t)cap) + 1) * k <= 1024);
            const bool thin_h = thin0 || thin1;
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
                //   [v2119] 加宽支（thin1-only = 多批 / 多 y 批）把门槛从 100 抬到 200 cycle：
                //   `multiB` 支每核要多付一次批级固定价（1 张 `ixB` 表、1 次 `a.px[xb]` GM 标量读 ≈73 cycle、
                //   跨批核多跑一段旋转 + 多一对 `Gather`）。这份价是**每核一次**、与 B 无关 ⇒ 同一个核在
                //   B 的两个解之间是抵消的；但 B 变小会让跨批核变多，其中一部分会进临界路径
                //   ⇒ 抬到 200 cycle（≈0.14 µs）留余量。单批支（thin0，c1/c7）仍是 100，与父包逐字同。
                const int64_t needC = thin0 ? 100 : 200;
                if ((bopt < capC) && (nqB <= 16) && ((nqB + 1) * k <= 1024) &&
                    ((curC - newC) >= needC)) {
                    cap = (int32_t)bopt;
                }
            }
        }
    return (cap < block_dim) ? cap : block_dim;
}
int main() {
  long long _m, _n, _k, _d, _bx, _by, _su, _wd, _f16, _bd;
  double _r;
  while (scanf("%lld %lld %lld %lld %lld %lld %lf %lld %lld %lld %lld",
               &_m, &_n, &_k, &_d, &_bx, &_by, &_r, &_su, &_wd, &_f16, &_bd) == 11) {
    const ge::DataType dt = (_f16 != 0) ? ge::DT_FLOAT16 : ge::DT_FLOAT;
    const int o1 = cap_of_v2116(_m, _n, _k, _d, _bx, _by, (float)_r,
                                (uint32_t)_su, dt, _wd != 0, (int32_t)_bd);
    const int o2 = cap_of_v2119(_m, _n, _k, _d, _bx, _by, (float)_r,
                                (uint32_t)_su, dt, _wd != 0, (int32_t)_bd);
    printf("%d %d\n", o1, o2);
  }
  return 0;
}