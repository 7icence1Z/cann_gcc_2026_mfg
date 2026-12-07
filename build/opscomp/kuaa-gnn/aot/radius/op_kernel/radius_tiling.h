#ifndef RADIUS_TILING_H
#define RADIUS_TILING_H
#include <cstdint>

// Tiling data for the radius FrameworkLaunch op (AscendOpTest wrapper).
// r and max_num_neighbors arrive as SCALAR INPUTS (index 2, 3) because the
// aclnngen code generator does not forward IR attr_desc into the aclnn call.
struct RadiusTilingData {
    uint32_t n;              // x rows
    uint32_t m;              // y rows
    uint32_t feature_dim;    // x/y columns
    uint32_t max_num_neighbors;  // per-query capacity K
    float r2;                // squared radius
    uint32_t ignore_same_index;  // 1 = drop x[i] when i == q
};

#endif // RADIUS_TILING_H
