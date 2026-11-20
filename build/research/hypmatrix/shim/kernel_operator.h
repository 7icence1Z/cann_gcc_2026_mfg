// hypmatrix：假的 kernel_operator.h —— 只把参数化模拟层引进来。
// 真机的 kernel_operator.h 由 CANN 提供；本文件只存在于 build/research/hypmatrix/shim/，
// 通过 g++ -I 抢在 CANN 头之前被找到（真机构建不经过这里）。
#pragma once
#include "ascendc_sim.h"
