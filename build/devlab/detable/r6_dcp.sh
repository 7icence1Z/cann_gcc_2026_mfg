#!/bin/bash
# r6 — 逐字取 DataCopyExtParams 的字段注释 + DataCopyPad(GM->UB) 的注释/重载，确认 srcStride 是
#      「块间间隔(gap)」还是「块起始跨距(stride)」，单位是字节还是 32B 块。
set +e
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
F1=$AH/asc/include/basic_api/kernel_struct_data_copy.h
F2=$AH/asc/include/interface/kernel_struct_data_copy.h
F3=$AH/asc/include/basic_api/kernel_operator_data_copy_intf.h
echo "=== struct DataCopyExtParams (basic_api) ==="
grep -n -A40 'struct DataCopyExtParams' $F1 | head -60
echo
echo "=== struct DataCopyExtParams (interface) ==="
grep -n -A40 'struct DataCopyExtParams' $F2 | head -60
echo
echo "=== DataCopyPad GM->UB overloads + doc ==="
grep -n -B12 -A6 'const GlobalTensor<T>& src' $F3 | head -80
