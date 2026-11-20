file(GLOB host_src ./*.cpp)
npu_op_library(cust_optiling TILING ${host_src})
