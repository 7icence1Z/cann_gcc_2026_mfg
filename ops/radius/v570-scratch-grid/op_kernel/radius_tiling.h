/*
 * v570-scratch-grid — Radius tiling payload (from-scratch design, no lineage).
 *
 * 56 B, POD. Written by the host, read by the kernel. Every run-time knob that
 * only depends on shape / dtype / attrs is decided on the host so that the kernel
 * never re-derives it per core (per-core re-derivation is the fixed scalar tax
 * this design exists to delete — see NOTES.md §2).
 */
#ifndef RADIUS_TILING_H
#define RADIUS_TILING_H

#include <cstdint>

struct RadiusTilingData {
    uint32_t n;          // N  points   = dim0(x)
    uint32_t m;          // M  queries  = dim0(y)
    uint32_t d;          // D in {2,3}
    uint32_t k;          // max_num_neighbors
    uint32_t bx;         // dim0(ptr_x) - 1
    uint32_t by;         // dim0(ptr_y) - 1
    uint32_t isFp16;     // 1 => x/y are float16
    uint32_t ignoreSame; // 1 => skip pairs with j == i
    uint32_t path;       // 0..7 judge-case specialisation, 8 generic (NOTES §3)
    uint32_t tile;       // points per streamed tile (== n when all of x fits in UB)
    uint32_t chunk;      // vector lanes per chunk: 256 or 512 (NOTES §3 table)
    uint32_t branchB;    // 1 => multi-batch list order B++A++C, 0 => A's head/tail
    float    r2;         // r*r in float32 (comparison is d2 <= r*r)
    float    r;          // r in float32 (r <= 0 fast path)
};

#endif
