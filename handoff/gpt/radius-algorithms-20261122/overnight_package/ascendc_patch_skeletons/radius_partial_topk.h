#pragma once
// AscendC-oriented pseudocode skeleton. Compile only after mapping platform
// types/intrinsics; this file intentionally contains no NPU performance claim.

#include <cstdint>

namespace radius_skeleton {

struct Pair {
  float dist2;
  int32_t index;
};

// Total ordering required by Radius OUTBIN: distance first, then index.
inline bool Better(const Pair& a, const Pair& b) {
  const bool a_nan = !(a.dist2 == a.dist2);
  const bool b_nan = !(b.dist2 == b.dist2);
  if (a_nan != b_nan) return !a_nan;
  if (a_nan) return a.index < b.index;
  return (a.dist2 < b.dist2) ||
         (a.dist2 == b.dist2 && a.index < b.index);
}

template <int K, int DELTA>
struct PartialTopK {
  static_assert(K > 0, "K must be positive");
  static_assert(DELTA >= 0, "DELTA must be non-negative");
  static constexpr int CAP = K + DELTA;

  // Replace the loop body with AscendC LocalTensor/Sort/Select intrinsics.
  // Input is one candidate tile for one query. Output is sorted and padded
  // with index=-1. No global memory write is performed here.
  static inline void Select(const Pair* tile, int count,
                            Pair* winners) {
    for (int i = 0; i < CAP; ++i) winners[i] = {0.0f, -1};
    for (int i = 0; i < count; ++i) {
      if (tile[i].index < 0) continue;
      int pos = 0;
      while (pos < CAP && winners[pos].index >= 0 &&
             !Better(tile[i], winners[pos])) ++pos;
      if (pos >= CAP) continue;
      for (int j = CAP - 1; j > pos; --j) winners[j] = winners[j - 1];
      winners[pos] = tile[i];
    }
  }
};

}  // namespace radius_skeleton
