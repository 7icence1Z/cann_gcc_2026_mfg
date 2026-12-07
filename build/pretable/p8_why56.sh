#!/bin/bash
set +e
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
V=/workspace/dsh/variants/v435cap
echo "===== 1. kernel .json 里有 tiling 尺寸字段吗 ====="
for j in $V/install/vendors/customize/op_impl/ai_core/tbe/kernel/ascend910b/radius/*.json; do
  echo "--- $j"; python3 -c "
import json,sys
d=json.load(open('$j'))
def walk(o,p=''):
    if isinstance(o,dict):
        for k,v in o.items():
            if isinstance(v,(dict,list)): walk(v,p+'/'+k)
            elif 'tiling' in k.lower() or 'size' in k.lower(): print('   ',p+'/'+k,'=',v)
    elif isinstance(o,list):
        for i,v in enumerate(o): walk(v,p+'[%d]'%i)
walk(d)
"; done
echo
echo "===== 2. 谁把 capacity 设成 56：op_impl_kernel_registry.h 结构体 ====="
sed -n '120,200p' $AH/include/register/op_impl_kernel_registry.h
echo
echo "===== 3. aclnn 侧 tiling buffer 分配（aclnn_radius.cpp 里 tiling 相关） ====="
grep -n "Tiling\|tiling" /workspace/dsh/variants/v435cap/proj/op_host/aclnn_radius.cpp 2>/dev/null | head -20
ls /workspace/dsh/variants/v435cap/proj/op_host/ 2>/dev/null | head
echo
echo "===== 4. nnopbase 里 max_tiling_data_size 的字符串/符号 ====="
for f in $AH/lib64/libnnopbase.so $AH/lib64/libregister.so $AH/lib64/libopbase.so; do
  [ -f $f ] && echo "--- $f" && strings -a $f | grep -iE 'max_tiling_data_size|tiling_data_size|TilingDataSize' | sort -u | head -6
done
echo done
