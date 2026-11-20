#!/bin/bash
set +e
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
echo "########## A) 全 include 树里搜 GatherOffsetParams / OffsetParams ##########"
grep -rn 'GatherOffsetParams\|OffsetParams' $AH/asc/include | head -10
echo "  (以上为空 ⇒ 该结构不存在)"
echo
echo "########## B) kernel_operator_vec_gather_intf.h 全文（4.4 KB，逐字） ##########"
cat -n $AH/asc/include/basic_api/kernel_operator_vec_gather_intf.h
echo
echo "########## C) kernel_struct_gather.h 全文（3.3 KB，逐字） ##########"
cat -n $AH/asc/include/basic_api/kernel_struct_gather.h
