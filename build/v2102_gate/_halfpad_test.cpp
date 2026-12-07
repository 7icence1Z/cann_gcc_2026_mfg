#include <cstdint>
#include <cstdio>
#include <cmath>
#include "D:/cann_gcc_2026_mfg/build/research/2dtile/shim2dt.h"
using namespace AscendC;

__gm__ unsigned char g_vec_ub[4096];

int main() {
    DataCopyPadExtParams<half> p;
    p.isPad = false;
    (void)p;
    std::printf("ok\n");
    return 0;
}
