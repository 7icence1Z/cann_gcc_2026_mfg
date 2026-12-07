#!/bin/bash
set +e
F=/usr/local/Ascend/cann-9.2.1/aarch64-linux/ascendc/include/basic_api/impl/kernel_operator_vec_gather_intf_impl.h
sed -n '100,230p' $F
echo "=== tail of file: CheckFuncGather etc ==="
grep -n "CheckFuncGather\b" -A 40 $F | tail -60
