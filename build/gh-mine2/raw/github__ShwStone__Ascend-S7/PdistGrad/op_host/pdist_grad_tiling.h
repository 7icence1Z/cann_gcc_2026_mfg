
#include "register/tilingdata_base.h"

namespace optiling {
BEGIN_TILING_DATA_DEF(PdistGradTilingData)
  TILING_DATA_FIELD_DEF(int32_t, vector_count);
  TILING_DATA_FIELD_DEF(int32_t, vector_length);
  TILING_DATA_FIELD_DEF(float, p);
END_TILING_DATA_DEF;

REGISTER_TILING_DATA_CLASS(PdistGrad, PdistGradTilingData)
}
