#!/bin/bash
set +e
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
OD=$AH/ccec_compiler/bin/llvm-objdump
KDIR=/workspace/run_9502/inst/v2325_b4/install/vendors/customize/op_impl/ai_core/tbe/kernel/ascend910b/radius
F32=$KDIR/Radius_815ed7957b416541c22117a9ed885284.o
F16=$KDIR/Radius_22c53a4a18159d4472122ada819cb76f.o
$OD -d --start-address=0x81800 --stop-address=0x81e80 $F32 > /tmp/dbg_f32.txt 2>&1
$OD -d --start-address=0xc3300 --stop-address=0xc3750 $F16 > /tmp/dbg_f16.txt 2>&1
wc -l /tmp/dbg_f32.txt /tmp/dbg_f16.txt
