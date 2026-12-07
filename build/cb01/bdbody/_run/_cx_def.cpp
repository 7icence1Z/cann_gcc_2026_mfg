#include <cmath>
#include <cstdint>
#include <cstdio>
static constexpr float kBlockTaxUsPerBlock = 0.0812f;  // t0(B) 的斜率，µs/块
    // 每查询机身（µs）。**必需与当前内核实现匹配**；机身被改写后此值必须重新标定（NOTES §⑨）。
    //   今天（每核 1 条）= 14 条依赖 op + 写路 60 + 查询点标量 165 = 1109 cycle @1.803 GHz = **0.615 µs**；
    //   本值取 0.300 µs（541 cycle）= 每核并发 L≈3 把依赖链盖住**之后**的机身。
    //   ⇒ 并发没落地时这一格应回填 0.615f（那时公式给出的就是 B=20 这个已知答案，见 NOTES §③/§⑧）。
    static constexpr float kBodyUsPerQuery = 0.300f;
    static constexpr int32_t kCapMax = 20;                 // 上限仍是 20，绝不越过

    static int32_t RadiusBestBlockDim(int64_t m) {
        if (m <= 0) { return kCapMax; }   // 空查询：内核在 Process 首行就 return，块数无意义 ⇒ 保持旧值
        double bstar = std::sqrt(static_cast<double>(m) * static_cast<double>(kBodyUsPerQuery)
                                 / static_cast<double>(kBlockTaxUsPerBlock));
        int32_t b = static_cast<int32_t>(std::ceil(bstar));
        if (b > kCapMax) { b = kCapMax; }
        if (b < 1) { b = 1; }
        return b;
    }
int main() {
    const int64_t ms[] = {0LL, 1LL, 2LL, 3LL, 4LL, 5LL, 6LL, 7LL, 8LL, 9LL, 10LL, 13LL, 20LL, 33LL, 40LL, 41LL, 74LL, 75LL, 100LL, 512LL, 1000LL, 5100LL, 6144LL, 20000LL, 65535LL, 65536LL, 1000000LL};
    for (int i = 0; i < (int)(sizeof(ms) / sizeof(ms[0])); ++i) {
        std::printf("%lld %d\n", (long long)ms[i], (int)RadiusBestBlockDim(ms[i]));
    }
    return 0;
}
