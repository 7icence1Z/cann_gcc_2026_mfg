#!/bin/bash
# p2_recon — 容量到底谁定：Tiling 注册签名 + codegen cmake + 生成 glue
set +e
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
echo "===== 1. GetTilingData 源码（tiling_context.h 380-420）====="
sed -n '370,425p' $AH/include/exe_graph/runtime/tiling_context.h
echo
echo "===== 2. GetRawTilingData ====="
grep -n "GetRawTilingData" -A8 $AH/include/exe_graph/runtime/tiling_context.h | head -30

echo
echo "===== 3. 注册 API：SetTiling / Tiling( ... size ) ====="
grep -rn "SetTiling" $AH/include/register/*.h | head -20
sed -n '80,110p' $AH/include/register/op_impl_registry.h
echo "--- op_def.h AICore ---"
grep -rn "SetTiling\|TilingDataSize\|tiling_data_size" $AH/include/register/op_def.h 2>/dev/null | head -20

echo
echo "===== 4. codegen cmake：npu_op_code_gen / npu_op_library ====="
for f in $(find $AH -name '*.cmake' 2>/dev/null | xargs grep -ln "npu_op_code_gen" 2>/dev/null | head -5); do
  echo "--- ${f#$AH/}"
  grep -n "TILING\|tiling" "$f" | head -25
done

echo
echo "===== 5. 生成 glue 里 Tiling 注册那一行（v373-ntab 的 build_out/autogen）====="
find /workspace/dsh/variants/v373-ntab/proj/build_out/autogen -maxdepth 2 -type f | head -20
grep -rn "Tiling(" /workspace/dsh/variants/v373-ntab/proj/build_out/autogen 2>/dev/null | head -10
grep -rn "2048\|max_tiling" /workspace/dsh/variants/v373-ntab/proj/build_out/autogen 2>/dev/null | head -10
echo "--- 生成的 op_host 里有没有 tiling size ---"
grep -rn "TILING_DATA_SIZE\|SetTiling\|TilingDataSize" /workspace/dsh/variants/v373-ntab/proj/build_out/autogen 2>/dev/null | head -10
echo "=== p2 done ==="
