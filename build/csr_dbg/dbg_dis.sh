#!/bin/bash
set +e
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
OD=$AH/ccec_compiler/bin/llvm-objdump
[ -x "$OD" ] || OD=$AH/bin/llvm-objdump
KDIR=/workspace/run_9502/inst/v2325_b4/install/vendors/customize/op_impl/ai_core/tbe/kernel/ascend910b/radius
F32=$KDIR/Radius_815ed7957b416541c22117a9ed885284.o
F16=$KDIR/Radius_22c53a4a18159d4472122ada819cb76f.o
echo "== tool =="; ls -la $OD
echo "== kernel dir =="; ls -la $KDIR
echo "== sections f32 =="; readelf -S $F32 | grep -E "Name|text|ascend|stack" | head -30
echo "== symbols f32 =="; readelf -sW $F32 | grep -E "FUNC" | head -30
echo "== dis f32 0x81a60..0x81e20 =="
$OD -d --start-address=0x81a60 --stop-address=0x81e20 $F32 2>&1 | tail -140
echo "== dis f16 0xc3400..0xc3720 =="
$OD -d --start-address=0xc3400 --stop-address=0xc3720 $F16 2>&1 | tail -120

echo "== plog crash records =="
ls -la /root/ascend/log/debug/plog 2>/dev/null | tail -5
grep -hE "pc start|vec error|507035|UB out" /root/ascend/log/debug/plog/plog-*.log 2>/dev/null | tail -20
