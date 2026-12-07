#!/bin/bash
# p4 — OP_ADD 宏的 tiling 注册路径 + IMPL_OP 宏 + 能否重注册容量
set +e
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
echo "===== 1. asc/op_def_registry.h 全文 ====="
cat $AH/include/register/asc/op_def_registry.h
echo
echo "===== 2. IMPL_OP / OP_IMPL 宏定义在哪 ====="
grep -rn "define IMPL_OP\b\|define IMPL_OP(\|define OP_IMPL\|RegisterOrGetOp" $AH/include/register/*.h | head -20
echo "--- op_impl_registry.h IMPL_OP 段 ---"
grep -n "IMPL_OP" -A12 $AH/include/register/op_impl_registry.h | sed -n '1,80p'
echo
echo "===== 3. 是否有其它算子样例用第二参数（含 samples 目录）====="
grep -rn "\.Tiling([^)]*," $AH 2>/dev/null | head -10
find / -maxdepth 4 -name 'ascendc_samples*' -o -maxdepth 4 -name 'samples' -type d 2>/dev/null | head -5
echo
echo "===== 4. tiling_data.h 里 dataSize/capacity 的文档 + TilingData 构造 ====="
sed -n '30,110p' $AH/include/exe_graph/runtime/tiling_data.h
echo
echo "===== 5. 我们包里有没有定义 NRC_GM_PLANE ====="
grep -rn "NRC_GM_PLANE" /workspace/dsh/variants/v373-ntab/src 2>/dev/null | grep -v 'define NRC_GM_PLANE 0' | head -5
grep -rn "NRC_GM_PLANE" /workspace/dsh/variants/v373-ntab/proj/op_kernel 2>/dev/null | head -3
echo "=== p4 done ==="
