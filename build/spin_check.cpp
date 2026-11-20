// 本地验证：v157 的空转依赖链在 -O2 下不会被删掉（否则侧信道整个是废的）。
// 扫一份 core_only.inc（由 build/extract_core.py 抽出）来量，不改包内任何文件。
#include <cstdio>
#include <cstdint>
#include <chrono>
#include <vector>
#define __aicore__
#define __gm__
#include "core_only.inc"

int main() {
    std::vector<int64_t> buf(4096, 0);
    int64_t ptrbuf[4] = {0, 0, 1, 2};
    for (int k = 0; k < 3; ++k) {
        RadiusCoreArgs a{};
        // layout0: n=2^22 -> nb=15; m=512 -> +64; bx=by=2 -> bcode=3 -> +48  => K=127 (满量程)
        a.n = (int64_t)1 << 22;
        a.m = 512;
        a.k = 32;
        a.bx = 2;
        a.by = 2;
        a.q0 = 0; a.q1 = 0;  // q1 == q0: 不扫任何 query，只量空转
        a.px = ptrbuf; a.py = ptrbuf;
        a.o0 = buf.data() + 64;
        a.o1 = a.o0 + 128;
        auto t0 = std::chrono::steady_clock::now();
        RadiusRunRange<2, false>(a);
        auto t1 = std::chrono::steady_clock::now();
        double ms = std::chrono::duration<double, std::milli>(t1 - t0).count();
        double iters = 127.0 * 6000.0;
        printf("run %d: K=127 spin=%.3f ms -> %.3f ns/iter (若 ~0 则循环被优化掉了)\n",
               k, ms, ms * 1e6 / iters);
    }
    RadiusCoreArgs z{};
    z.n = 1; z.m = 1; z.k = 32; z.bx = 1; z.by = 1; z.q0 = 0; z.q1 = 0;
    z.px = ptrbuf; z.py = ptrbuf;
    z.o0 = buf.data() + 64; z.o1 = z.o0 + 128;
    auto t0 = std::chrono::steady_clock::now();
    RadiusRunRange<2, false>(z);
    auto t1 = std::chrono::steady_clock::now();
    printf("K=0 对照: %.4f ms\n", std::chrono::duration<double, std::milli>(t1 - t0).count());
    return 0;
}
