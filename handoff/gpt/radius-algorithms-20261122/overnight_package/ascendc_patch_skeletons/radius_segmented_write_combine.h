#pragma once
// AscendC-oriented skeleton: segmented winner emission + compact writeback.
// This avoids full candidate writeback; it does not claim NPU compilation.
#include "radius_partial_topk.h"

namespace radius_skeleton {

template <int K, int TILE>
struct SegmentedWriteCombine {
  // Each tile writes exactly K records to a contiguous scratch segment.
  // A later merge consumes only these segments and emits final OUTBIN.
  static inline int EmitTile(const Pair* candidates, int count,
                             Pair* scratch, int32_t query_id) {
    Pair local[K];
    PartialTopK<K, 0>::Select(candidates, count, local);
    for (int i = 0; i < K; ++i) scratch[i] = local[i];
    (void)query_id; // query is encoded by the caller's segment offset.
    return K;
  }

  static inline void MergeSegments(const Pair* segments, int nsegments,
                                   Pair* out) {
    Pair merged[K * 2];
    int used = 0;
    for (int s = 0; s < nsegments; ++s) {
      for (int i = 0; i < K; ++i) {
        const Pair p = segments[s * K + i];
        if (p.index < 0) continue;
        int pos = 0;
        while (pos < used && !Better(p, merged[pos])) ++pos;
        if (pos >= K) continue;
        if (used < K) ++used;
        for (int j = used - 1; j > pos; --j) merged[j] = merged[j - 1];
        merged[pos] = p;
      }
    }
    for (int i = 0; i < K; ++i) out[i] = (i < used) ? merged[i] : Pair{0.0f, -1};
  }
};

} // namespace radius_skeleton
