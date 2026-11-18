cmake_minimum_required(VERSION 3.16)
project(radius_ut CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

# tikicpulib 提供 imported target tikicpulib::<SoC>（Ascend910B3 -> series ascend910B1）。
# 它自己带齐 include（tikcfw / tikcfw/impl / interface / ascendc/highlevel_api / include/base）
# 和链接（-lcpudebug / cpudebug_stubreg / cpudebug_cceprint / cpudebug_npuchk / -lpem_davinci）。
find_package(tikicpulib REQUIRED)

add_executable(ut main.cpp)
target_include_directories(ut PRIVATE ${CMAKE_CURRENT_SOURCE_DIR})
target_link_libraries(ut PRIVATE tikicpulib::Ascend910B3)
