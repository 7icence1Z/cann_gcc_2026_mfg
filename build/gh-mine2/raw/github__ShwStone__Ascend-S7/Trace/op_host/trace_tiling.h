
#include "register/tilingdata_base.h"

namespace optiling {
BEGIN_TILING_DATA_DEF(TraceTilingData)
  TILING_DATA_FIELD_DEF(int, count);
  TILING_DATA_FIELD_DEF(int, step);
  TILING_DATA_FIELD_DEF(int, tile_length);
END_TILING_DATA_DEF;

REGISTER_TILING_DATA_CLASS(Trace, TraceTilingData)
}
