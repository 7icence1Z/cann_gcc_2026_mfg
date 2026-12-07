#!/bin/bash
set +e
OD=/usr/local/Ascend/cann-9.2.1/aarch64-linux/ccec_compiler/bin/llvm-objdump
A=/workspace/run_9502/inst/dbgA/install/vendors/customize/op_impl/ai_core/tbe/kernel/ascend910b/radius/Radius_815ed7957b416541c22117a9ed885284.o
B=/workspace/run_9502/inst/v2325/install/vendors/customize/op_impl/ai_core/tbe/kernel/ascend910b/radius/Radius_815ed7957b416541c22117a9ed885284.o
echo "@@ dbgA symbols"
$OD -t $A | grep -a "mix_aiv"
echo "@@ v2325 symbols"
$OD -t $B | grep -a "mix_aiv"
echo "@@ dbgA around fault 0x8167c"
$OD -d --start-address=0x814e0 --stop-address=0x81760 $A | tail -80
