// hbm_tiling.h -- tiling for the HbmStream micro-rig.  Everything that varies per
// arm travels in the `par` int32 input so ONE binary serves every cell.
#ifndef HBM_TILING_H
#define HBM_TILING_H

#include <cstdint>

struct HbmTiling {
    uint32_t blockDim;   // AIV blocks (KERNEL_TYPE_AIV_ONLY => blockDim counts AIV)
    uint32_t pad;
};

#endif  // HBM_TILING_H
