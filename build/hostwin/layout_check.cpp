#include <cstdio>
#include <cstddef>
#include "radius_tiling.h"
int main() {
    printf("sizeof=%zu\n", sizeof(RadiusTilingData));
    printf("off.n=%zu off.m=%zu off.r2=%zu off.r=%zu off.winMode=%zu\n",
        offsetof(RadiusTilingData, n), offsetof(RadiusTilingData, m),
        offsetof(RadiusTilingData, r2), offsetof(RadiusTilingData, r),
        offsetof(RadiusTilingData, winMode));
    RadiusTilingData t{}; printf("default winMode=%u\n", t.winMode);
    return 0;
}
