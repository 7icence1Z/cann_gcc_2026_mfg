#pragma once
// AscendC-oriented skeleton: query-major persistent route.
// A fixed worker repeatedly pulls query IDs, reuses the candidate tile in UB,
// and emits one query's exact top-K before advancing. Performance is pending
// real AscendC compilation and timing.
#include "radius_partial_topk.h"

namespace radius_skeleton {

template <int DIM, int K, int QUERY_BATCH>
struct QueryMajorPersistent {
  static inline void ProcessBatch(const float* candidates, int n,
                                  const float* queries, int qcount,
                                  float radius2, Pair* out) {
    for (int q = 0; q < qcount; ++q) {
      Pair best[K];
      for (int i = 0; i < K; ++i) best[i] = {0.0f, -1};
      for (int j = 0; j < n; ++j) {
        float d2 = 0.0f;
        for (int d = 0; d < DIM; ++d) {
          float z = candidates[j * DIM + d] - queries[q * DIM + d];
          d2 += z * z;
        }
        if (!(d2 == d2) || d2 > radius2) continue;
        Pair p{d2, j};
        int pos = 0;
        while (pos < K && best[pos].index >= 0 && !Better(p, best[pos])) ++pos;
        if (pos >= K) continue;
        for (int t = K - 1; t > pos; --t) best[t] = best[t - 1];
        best[pos] = p;
      }
      for (int i = 0; i < K; ++i) out[q * K + i] = best[i];
    }
  }
};

} // namespace radius_skeleton
