// fixpipe_tiling.h -- tiling for the FixPipeBw micro-rig.  Two fields only; the
// whole experiment is driven by the `par` int32 input so that ONE compiled
// binary serves every arm (no per-arm launch-cost difference).
#ifndef FIXPIPE_TILING_H
#define FIXPIPE_TILING_H

#include <cstdint>

struct FixPipeTiling {
    uint32_t blockDim;   // AI Core (AIC) count; MIX 1:2 => 2x this many AIVs
    uint32_t pad;
};

#endif  // FIXPIPE_TILING_H
