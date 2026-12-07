#!/bin/bash
set +e
R=/workspace/run_9502
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
echo "== AH bin tools =="
ls $AH/bin | head -60
echo "== AH tools =="
ls $AH/tools 2>/dev/null | head
echo "== llvm dirs =="
ls $AH/compiler/ccec_compiler/bin 2>/dev/null | grep -i -E "objdump|readelf|llvm" | head
find $AH -maxdepth 4 -name "*objdump*" 2>/dev/null | head
echo "== grep disasm scripts in run root =="
grep -l -i -E "objdump|disasm|VGATHER" $R/*.sh $R/*.py 2>/dev/null
echo "== /tmp recent =="
ls -lat /tmp | head -30
echo "== kernel o =="
ls -la $R/inst/v2325_b4/proj/build_out/*/op_kernel/* 2>/dev/null | head
find $R/inst/v2325_b4/proj/build_out -name "*.o" | head
echo "== npu-smi =="
npu-smi info 2>&1 | head -25
