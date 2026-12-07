#include <cstdint>
#include <cstdio>
namespace AscendC {
int64_t g_fuzz_bn = 1;
int64_t g_fuzz_bid = 0;
}
#include "radius.cpp"
int main() {
    RadiusTilingData td{};
    td.n = 3; td.m = 1; td.d = 2; td.k = 2; td.bx = 1; td.by = 1;
    td.r = 1.5f; td.r2 = 2.25f;
    float x[6] = {0, 0, 1, 0, 5, 5};
    float y[2] = {0, 0};
    int64_t px[2] = {0, 3}, py[2] = {0, 1};
    int64_t out[4] = {777, 777, 777, 777};
    KernelRadius<float> op;
    op.Init(x, y, px, py, out);
    op.SetTiling(td);
    op.Process();
    printf("%lld %lld %lld %lld\n", (long long)out[0], (long long)out[1], (long long)out[2], (long long)out[3]);
    return 0;
}
