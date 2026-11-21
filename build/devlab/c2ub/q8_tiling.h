// q8_tiling.h -- tiling for the int8 Fixpipe probe.  Everything per-arm travels
// in the `par` int32 input so ONE binary serves every cell.
#ifndef Q8_TILING_H
#define Q8_TILING_H

#include <cstdint>

struct Q8Tiling {
    uint32_t blockDim;   // AI Core (AIC) count; MIX 1:2 => 2x this many AIVs
    uint32_t pad;
};

#endif  // Q8_TILING_H
