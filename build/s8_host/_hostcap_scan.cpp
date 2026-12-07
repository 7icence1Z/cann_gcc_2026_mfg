#include <cstdio>
#include <cstdint>
namespace ge { enum DataType { DT_FLOAT = 0, DT_FLOAT16 = 1 }; }

static int cap_of_v2358_s8_t5(int64_t m, int64_t n, int64_t k, int64_t d,
                          int64_t bx, int64_t by, float r,
                          uint32_t SMALL_US, ge::DataType dtype_x,
                          bool wide_axis, int32_t bdim) {
    const int32_t block_dim = bdim;
    (void)n; (void)k; (void)d; (void)r; (void)bx; (void)by; (void)dtype_x; (void)SMALL_US;
    const int64_t kNqTarget = 5;   // 包内 op_host 的原文取值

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
            // ===== [v2358-s8 · 复合变量之二] `nq <= kNqTarget`：让内核的批宽 `Sb` 吃得到 7 路 =====
            //   逐字移植 `ops/radius/v2357-nq7/op_host/radius.cpp` 的 11 行，只把字面量 7 提成 `kNqTarget`。
            //   为什么必须与内核 S=8 同发（唯一变量的例外，`AGENTS` 远端交接硬性规则第 5 条）：
            //     · 内核批宽 `Sb = min(SM=8, nq, CAP_TL/as, room/perSlot)` ⇒ **`nq` 是它的硬上界**。
            //       判题四格今天的 `nq` = 4/4/3（c1/c7/c2·c8），`Sb` 恒 = nq ⇒ 内核那条路
            //       **逐字节不变、预期收益 0**（只有 n=2048 的 `Tb: 2→4` 与 c8 的 `2→3` 白拿）。【已插桩实测】
            //     · 反过来 `nq=7` 单独发（= v2357-nq7）把每核机身涨 ~1.75×，`v2115`/`v2119` 已判负；
            //       只有配上 S=7 条独立链（判题机实测独立链 5 条同时飞、比串行快 5.0×，`v2347-lat4`）
            //       才可能把机身涨幅吃回来。两半互为条件 ⇒ 不能拆。
            //   为什么不动 ms 四格：本段在 `if (!wide_axis)` 内 ⇒ `wide_axis`（c3-c6）根本不经过；
            //   `m >= 64` 的门再把 c2/c8（m=42/43）挡在外面 —— 它们的 `Sb` 由 `nq=3` 决定，
            //   压核只会加 `t0(B)` 的派发税、一分并行度都换不来。
            if (m >= 64) {
                const int64_t capT = (m + kNqTarget - 1) / kNqTarget;   // = ceil(m/kNqTarget)
                if ((capT > 0) && (capT < (int64_t)cap)) { cap = (int32_t)capT; }
            }
        // [v2121] 回滚 v2115/v2119 thin0/thin1 成本模型降 B（T30 c1 6.853 -> 8.407 us 退化），保留 v2098 bstar
        }
    return (cap < block_dim) ? cap : block_dim;
}


static int cap_of_v2358_s8_t6(int64_t m, int64_t n, int64_t k, int64_t d,
                          int64_t bx, int64_t by, float r,
                          uint32_t SMALL_US, ge::DataType dtype_x,
                          bool wide_axis, int32_t bdim) {
    const int32_t block_dim = bdim;
    (void)n; (void)k; (void)d; (void)r; (void)bx; (void)by; (void)dtype_x; (void)SMALL_US;
    const int64_t kNqTarget = 6;   // 包内 op_host 的原文取值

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
            // ===== [v2358-s8 · 复合变量之二] `nq <= kNqTarget`：让内核的批宽 `Sb` 吃得到 7 路 =====
            //   逐字移植 `ops/radius/v2357-nq7/op_host/radius.cpp` 的 11 行，只把字面量 7 提成 `kNqTarget`。
            //   为什么必须与内核 S=8 同发（唯一变量的例外，`AGENTS` 远端交接硬性规则第 5 条）：
            //     · 内核批宽 `Sb = min(SM=8, nq, CAP_TL/as, room/perSlot)` ⇒ **`nq` 是它的硬上界**。
            //       判题四格今天的 `nq` = 4/4/3（c1/c7/c2·c8），`Sb` 恒 = nq ⇒ 内核那条路
            //       **逐字节不变、预期收益 0**（只有 n=2048 的 `Tb: 2→4` 与 c8 的 `2→3` 白拿）。【已插桩实测】
            //     · 反过来 `nq=7` 单独发（= v2357-nq7）把每核机身涨 ~1.75×，`v2115`/`v2119` 已判负；
            //       只有配上 S=7 条独立链（判题机实测独立链 5 条同时飞、比串行快 5.0×，`v2347-lat4`）
            //       才可能把机身涨幅吃回来。两半互为条件 ⇒ 不能拆。
            //   为什么不动 ms 四格：本段在 `if (!wide_axis)` 内 ⇒ `wide_axis`（c3-c6）根本不经过；
            //   `m >= 64` 的门再把 c2/c8（m=42/43）挡在外面 —— 它们的 `Sb` 由 `nq=3` 决定，
            //   压核只会加 `t0(B)` 的派发税、一分并行度都换不来。
            if (m >= 64) {
                const int64_t capT = (m + kNqTarget - 1) / kNqTarget;   // = ceil(m/kNqTarget)
                if ((capT > 0) && (capT < (int64_t)cap)) { cap = (int32_t)capT; }
            }
        // [v2121] 回滚 v2115/v2119 thin0/thin1 成本模型降 B（T30 c1 6.853 -> 8.407 us 退化），保留 v2098 bstar
        }
    return (cap < block_dim) ? cap : block_dim;
}


static int cap_of_v2358_s8_t7(int64_t m, int64_t n, int64_t k, int64_t d,
                          int64_t bx, int64_t by, float r,
                          uint32_t SMALL_US, ge::DataType dtype_x,
                          bool wide_axis, int32_t bdim) {
    const int32_t block_dim = bdim;
    (void)n; (void)k; (void)d; (void)r; (void)bx; (void)by; (void)dtype_x; (void)SMALL_US;
    const int64_t kNqTarget = 7;   // 包内 op_host 的原文取值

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
            // ===== [v2358-s8 · 复合变量之二] `nq <= kNqTarget`：让内核的批宽 `Sb` 吃得到 7 路 =====
            //   逐字移植 `ops/radius/v2357-nq7/op_host/radius.cpp` 的 11 行，只把字面量 7 提成 `kNqTarget`。
            //   为什么必须与内核 S=8 同发（唯一变量的例外，`AGENTS` 远端交接硬性规则第 5 条）：
            //     · 内核批宽 `Sb = min(SM=8, nq, CAP_TL/as, room/perSlot)` ⇒ **`nq` 是它的硬上界**。
            //       判题四格今天的 `nq` = 4/4/3（c1/c7/c2·c8），`Sb` 恒 = nq ⇒ 内核那条路
            //       **逐字节不变、预期收益 0**（只有 n=2048 的 `Tb: 2→4` 与 c8 的 `2→3` 白拿）。【已插桩实测】
            //     · 反过来 `nq=7` 单独发（= v2357-nq7）把每核机身涨 ~1.75×，`v2115`/`v2119` 已判负；
            //       只有配上 S=7 条独立链（判题机实测独立链 5 条同时飞、比串行快 5.0×，`v2347-lat4`）
            //       才可能把机身涨幅吃回来。两半互为条件 ⇒ 不能拆。
            //   为什么不动 ms 四格：本段在 `if (!wide_axis)` 内 ⇒ `wide_axis`（c3-c6）根本不经过；
            //   `m >= 64` 的门再把 c2/c8（m=42/43）挡在外面 —— 它们的 `Sb` 由 `nq=3` 决定，
            //   压核只会加 `t0(B)` 的派发税、一分并行度都换不来。
            if (m >= 64) {
                const int64_t capT = (m + kNqTarget - 1) / kNqTarget;   // = ceil(m/kNqTarget)
                if ((capT > 0) && (capT < (int64_t)cap)) { cap = (int32_t)capT; }
            }
        // [v2121] 回滚 v2115/v2119 thin0/thin1 成本模型降 B（T30 c1 6.853 -> 8.407 us 退化），保留 v2098 bstar
        }
    return (cap < block_dim) ? cap : block_dim;
}

int main() {
  long long _m,_n,_k,_d,_bx,_by,_su,_wd,_f16,_bd; double _r;
  const char *f = "%lld %lld %lld %lld %lld %lld %lf %lld %lld %lld %lld";
  while (scanf(f, &_m,&_n,&_k,&_d,&_bx,&_by,&_r,&_su,&_wd,&_f16,&_bd) == 11) {
    const ge::DataType dt = (_f16 != 0) ? ge::DT_FLOAT16 : ge::DT_FLOAT;
    int v[3];
    v[0] = cap_of_v2358_s8_t5(_m,_n,_k,_d,_bx,_by,(float)_r,(uint32_t)_su,dt,_wd!=0,(int32_t)_bd);
    v[1] = cap_of_v2358_s8_t6(_m,_n,_k,_d,_bx,_by,(float)_r,(uint32_t)_su,dt,_wd!=0,(int32_t)_bd);
    v[2] = cap_of_v2358_s8_t7(_m,_n,_k,_d,_bx,_by,(float)_r,(uint32_t)_su,dt,_wd!=0,(int32_t)_bd);
    printf("%lld", _m);
    for (int i = 0; i < 3; ++i) { const long long b = v[i]; const long long q = (b > 0) ? ((_m + b - 1) / b) : -1; printf(" %lld/%lld", b, q); }
    printf("\n");
  }
  return 0;
}