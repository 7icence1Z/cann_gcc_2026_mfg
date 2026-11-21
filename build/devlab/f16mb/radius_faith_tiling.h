#ifndef RADIUS_FAITH_TILING_H
#define RADIUS_FAITH_TILING_H
#include <cstdint>

// v414-faith: the only tiling the thin host shell feeds the verbatim CORE.
struct RadiusFaithTilingData {
    uint32_t m;         // queries
    uint32_t k;         // slots per query
    uint32_t n;         // points
    uint32_t d;         // 2 or 3
    uint32_t blockDim;  // launch block dim (informational in-kernel)
    uint32_t isFp16;    // x/y dtype selector
    uint32_t ignSame;   // ignore_same_index
    uint32_t bx;        // x batches   (1 = single batch, ptr_x unused)
    uint32_t by;        // y batches   (1 = single batch, ptr_y unused)
    float    r;         // original radius (CORE gate uses r>0)
    float    r2;        // r*r, float32, exactly as the judge host computes it
};

#endif  // RADIUS_FAITH_TILING_H
