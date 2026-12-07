// 自动生成（build/bd10_cores.py）：证明包内**实际那一行**在同样的声明下合法
#include <cstdint>
#include <cstdio>
int main() {
    const int32_t num_cores_aiv = 40;      // host L19-22
    const int64_t kk = 32;                 // host L96-99
    const int64_t nn = 448;
    const int64_t ms[] = {0, 1, 19, 20, 39, 40, 41, 75, 1536, 5376, 22272, 43264};
    for (int i = 0; i < (int)(sizeof(ms) / sizeof(ms[0])); ++i) {
        const int64_t m = ms[i];
        const int64_t n = nn;
        const bool wide_axis = (n >= 8192) || ((m > 0) && (m * kk >= 65536));
        int32_t block_dim = num_cores_aiv;
        if (m > 0 && m < static_cast<int64_t>(block_dim)) { block_dim = static_cast<int32_t>(m); }
        int32_t cap = wide_axis ? block_dim : (m >= 40 ? 10 : 20);
        if (cap < block_dim) { block_dim = cap; }
        if (block_dim < 1) { block_dim = 1; }
        std::printf("m=%-6lld wide=%d cap=%-3d blockDim=%-3d\n",
                    (long long)m, (int)wide_axis, (int)cap, (int)block_dim);
    }
    return 0;
}
