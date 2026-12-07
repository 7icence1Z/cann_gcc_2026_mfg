#!/bin/bash
# p3_recon — aclnn 路径里 tiling 缓冲多大；注册 API 有没有尺寸参数
set +e
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
A=/workspace/dsh/variants/v373-ntab/proj/build_out/autogen
echo "===== 1. autogen/aclnn_radius.cpp 里 tiling 相关 ====="
wc -l $A/aclnn_radius.cpp
grep -n "Tiling\|tiling" $A/aclnn_radius.cpp | head -50

echo
echo "===== 2. op_def.h 里所有 Tiling/TilingData 相关声明 ====="
grep -n "Tiling\|TilingData" $AH/include/register/op_def.h | head -40

echo
echo "===== 3. 全 toolkit 里 .Tiling( 的用法（看有没有带尺寸的）====="
grep -rn "\.Tiling(" --include=*.cpp --include=*.h --include=*.hpp $AH 2>/dev/null | head -20
grep -rn "IMPL_OP.*Tiling\|Tiling(optiling" $AH 2>/dev/null | head -20

echo
echo "===== 4. max_tiling_data_size 结构体 ====="
sed -n '140,175p' $AH/include/register/op_impl_kernel_registry.h

echo
echo "===== 5. samples/模板里 tiling 数据结构注册宏 ====="
grep -rn "REGISTER_TILING_DATA_CLASS\|BEGIN_TILING_DATA_DEF" $AH/include/register/tilingdata_base.h | head -10
sed -n '1,60p' $AH/include/register/tilingdata_base.h

echo
echo "===== 6. 我们包里的 op_host CMakeLists 与 autogen 生成 ====="
cat /workspace/dsh/variants/v373-ntab/proj/op_host/CMakeLists.txt
echo "--- autogen ini 里有没有 tiling 尺寸 ---"
grep -rn "tiling\|Tiling" $A/*.ini 2>/dev/null | head -10
echo "=== p3 done ==="
