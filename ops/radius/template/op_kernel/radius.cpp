// Kernel侧核函数实现
#include "kernel_operator.h"

#include "radius_tiling.h"
#include "tiling_key_radius.h"

template <class DT_X>
class KernelRadius {
public:
    __aicore__ inline KernelRadius() {}
    __aicore__ inline void Init(GM_ADDR x, GM_ADDR y, GM_ADDR ptr_x, GM_ADDR ptr_y, GM_ADDR out, uint32_t length) {

    }
    __aicore__ inline void Process() {

    }
private:

};

template <typename DT_X>
 __global__ __aicore__ void radius(GM_ADDR x, GM_ADDR y, GM_ADDR ptr_x, GM_ADDR ptr_y, GM_ADDR out, GM_ADDR workspace, GM_ADDR tiling) {
    REGISTER_TILING_DEFAULT(RadiusTilingData);
    GET_TILING_DATA_WITH_STRUCT(RadiusTilingData, tiling_data, tiling);
    KernelRadius<DT_X> op;
    op.Init(x, y, ptr_x, ptr_y, out, tiling_data.length);
    op.Process();
}
