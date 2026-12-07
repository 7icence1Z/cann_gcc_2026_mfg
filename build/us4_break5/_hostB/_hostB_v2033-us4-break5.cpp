
#include <cstdio>
#include <cstdint>
namespace ge { typedef int DataType; static const DataType DT_FLOAT16 = 0; }
typedef ge::DataType ge_dt;
using ge::DT_FLOAT16;
struct Ctx { int32_t v = 0; void SetBlockDim(int32_t b) { v = b; } };
static int32_t run(int64_t m, ge_dt dtype_x, bool wide_axis, int32_t block_dim_in) {
    Ctx *context = new Ctx();
    int32_t block_dim = block_dim_in;
        // ===== [v2033 · 破地板 E3] 核数由「块价 vs 机身价」的价差判据求最优（替掉 v2031 的 `m<=24→8` 台阶）=====
        // 模型 `t(B) = t0(B) + prep + ⌈m/B⌉·β`、`t0(B) = t0(20) − c·(20−B)`。
        // **四个常数各有一个判题机读数，且四个读数被这套式子同时对上（残差 0，但每 dtype 只有 2 点
        //   ⇒ 这是"恰好定解"的拟合，不是过定约束，别当证明）**：
        //   t0(20) = 5.090 µs   `v623-entryfloor`（进 Process 即 return，c1 单格）
        //   c      = 0.081 µs/块 (5.090−3.547)/19，`v579-bd1probe` 是 B=1 空核 3.547 µs；
        //             上界 0.123~0.129 由 `v1702` 的 `cap=10` 那发反解（c2 −0.54 / c8 −0.60、Δ⌈m/B⌉=1）
        //   β/prep: fp32 (c1 7.31 − c2 6.71)/2 = **0.300 / 1.020**；fp16 (c7 7.80 − c8 7.04)/2 = **0.380 / 1.190**
        //             —— 差值法只用"同一 dtype 的两格"，与 t0 无关 ⇒ 对 c 的取值免疫。
        //   `⌈m/B⌉` 在 B=20 时：c1/c7(m=75)=4、c2/c8(m∈[25,30])=2 —— 这正是上式的两个点。
        // ⇒ `B* = argmin_{B∈[8,20]} c·B + β·⌈m/B⌉`，c 取区间中值 0.10。
        //   只接受**比 B=20 便宜 ≥ 0.30 µs** 的解：0.30 = 判题机 c1/c7 重复性 ±0.05 的 6 倍，
        //   且能滤掉"增益在 c 的区间内会翻符号"的解（c1/c7 的增益随 c=0.081→0.125 走 0.15→0.35，
        //   而 c2/c8 走 0.43→0.95 ⇒ 前者是掷硬币、后者是稳赢；门槛正好切在中间）。
        //   纯 shape 量（m / d / dtype），不含格号、不含 m*k 签名 ⇒ 任意 shape 成立；`wide_axis` 仍原样返回。
        //   落点（`build/us4_break5/ledger.py` 全表）：c2/c8 ⇒ B*=10（省 0.4~0.9 µs）；c1/c7 ⇒ 留在 20。
        const double c_blk = 0.100;                        // µs / 块（区间 [0.081, 0.125] 的中值）
        const double beta_q = (dtype_x == ge::DT_FLOAT16) ? 0.380 : 0.300;   // µs / 查询
        int64_t us_cap = 20;
        if (m > 0) {
            const double f20 = c_blk * 20.0 + beta_q * (double)(int64_t)((m + 19) / 20);
            double best = f20;
            int64_t bestB = 20;
            for (int64_t B = 8; B < 20; ++B) {
                const double f = c_blk * (double)B + beta_q * (double)(int64_t)((m + B - 1) / B);
                if (f < best - 1e-9) { best = f; bestB = B; }
            }
            if (f20 - best >= 0.30) { us_cap = bestB; }
        }
        int32_t cap = wide_axis ? block_dim : (int32_t)us_cap;
        if (cap < block_dim) { block_dim = cap; }
        if (block_dim < 1) { block_dim = 1; }
        context->SetBlockDim(block_dim);
    int32_t r = context->v;
    delete context;
    return r;
}
int main() {
    struct Row { const char *tag; int64_t m; ge_dt dt; bool wide; };
    Row rows[] = {
        {"c1  (m=75, fp32, single)",  75,   1, false},
        {"c7  (m=75, fp16, single)",  75,   DT_FLOAT16, false},
        {"c2  (m=25, fp32, multi)",   25,   1, false},
        {"c2  (m=28, fp32, multi)",   28,   1, false},
        {"c2  (m=30, fp32, multi)",   30,   1, false},
        {"c8  (m=25, fp16, multi)",   25,   DT_FLOAT16, false},
        {"c8  (m=28, fp16, multi)",   28,   DT_FLOAT16, false},
        {"c8  (m=30, fp16, multi)",   30,   DT_FLOAT16, false},
        {"--  (m=20, fp32)",          20,   1, false},
        {"--  (m=24, fp32)",          24,   1, false},
        {"--  (m=40, fp32)",          40,   1, false},
        {"--  (m=64, fp32)",          64,   1, false},
        {"--  (m=100, fp32)",         100,  1, false},
        {"--  (m=512, fp32)",         512,  1, false},
        {"ms  (m=1500, fp32, wide)",  1500, 1, true},
        {"ms  (m=5100, fp32, wide)",  5100, 1, true},
        {"ms  (m=5100, fp16, wide)",  5100, DT_FLOAT16, true},
        {"edge(m=0, fp32)",           0,    1, false},
    };
    printf("%-28s %6s %8s %10s %s\n", "形状", "m", "B(可用核)", "B(本包)", "B(父包台阶)");
    for (auto &r : rows) {
        int64_t m = r.m;
        if (m < 0) m = 0;
        int32_t allowed = (int32_t)((m > 0 && m < 40) ? m : (m > 0 ? 40 : 1));  // host L164-167
        int32_t got = run(r.m, r.dt, r.wide, allowed);
        // 对照：父包 v2031 的台阶 `us_cap = (m>0 && m<=24) ? 8 : 20`
        int32_t old_cap = (r.m > 0 && r.m <= 24) ? 8 : 20;
        int32_t old = r.wide ? allowed : old_cap;
        if (old > allowed) old = allowed;
        if (old < 1) old = 1;
        printf("%-28s %6lld %8d %10d %d\n", r.tag, (long long)r.m, allowed, got, old);
    }
    return 0;
}
