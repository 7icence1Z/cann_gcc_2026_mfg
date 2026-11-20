#include <cstdint>
#include <cstddef>
#include "shim2dt.h"
using namespace AscendC;
void f() {
  LocalTensor<uint32_t> ix(TPosition::VECCALC, 0u, 64u);
  CreateVecIndex(ix, (uint32_t)0u, 64u);
}
