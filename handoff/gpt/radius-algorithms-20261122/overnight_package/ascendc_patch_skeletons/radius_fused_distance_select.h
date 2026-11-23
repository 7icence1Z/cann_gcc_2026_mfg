#pragma once
// Dataflow skeleton for fused distance -> radius filter -> fixed-K select.
#include "radius_partial_topk.h"

namespace radius_skeleton {

template <int DIM, int K>
struct FusedDistanceSelect {
  // x_tile is [count,DIM], query is [DIM]. out is K sorted pairs.
  // Platform mapping: GM->UB copy, vector FMA/reduce, then Select.
  static inline void Run(const float* x_tile, int count, int32_t candidate_base,
                         const float* query, float radius2,
                         int32_t query_id, bool ignore_same,
                         Pair* out) {
    Pair candidates[256];  // Replace by UB-sized tile at integration time.
    int kept = 0;
    for (int i = 0; i < count; ++i) {
      const int32_t id = candidate_base + i;
      if (ignore_same && id == query_id) continue;
      float d = 0.0f;
      for (int d0 = 0; d0 < DIM; ++d0) {
        const float z = x_tile[i * DIM + d0] - query[d0];
        d += z * z;
      }
      // NaN fails the radius predicate and must never enter OUTBIN.
      if (!(d == d) || d > radius2) continue;
      if (kept < 256) candidates[kept++] = {d, id};
    }
    Pair winners[K];
    PartialTopK<K, 0>::Select(candidates, kept, winners);
    for (int i = 0; i < K; ++i) out[i] = winners[i];
  }
};

}  // namespace radius_skeleton
