#ifndef IDXRIG_TILING_H
#define IDXRIG_TILING_H
#include <cstdint>

// idxrig: micro-bench shell for the "ideal tight full scan" question.
// Everything the kernel needs beyond n travels in the `par` int32 tensor
// (mode / nq / iters), NOT in attrs -- that keeps the aclnn signature minimal
// and removes any dependence on msopgen attr inference.
struct IdxRigTiling {
    uint32_t n;        // points
    uint32_t nq;       // informational copy of par[1]
    uint32_t blockDim;
    uint32_t pad;
};

#endif  // IDXRIG_TILING_H
