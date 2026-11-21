#!/bin/bash
# c2ub survey: enumerate every L0C->out API in CANN 9.2.1
SDK=/usr/local/Ascend/cann-9.2.1
INC=$SDK/asc/include
echo "=== LOAD ==="
uptime
echo "=== NPROC ==="
nproc
echo "=== BISHENG_PROCS ==="
ps -e -o comm= | grep -x bisheng | wc -l
echo "=== INCLUDE DIRS ==="
ls -d $INC/* 2>/dev/null
echo "=== find basic_api fixpipe/mm/copy headers ==="
ls $INC/basic_api/ 2>/dev/null | head -80
echo "=== all headers mentioning copy_matrix_cc_to ==="
grep -rln "copy_matrix_cc_to" $SDK 2>/dev/null | head -40
echo "=== all headers mentioning Fixpipe ==="
grep -rln "Fixpipe" $SDK/asc $SDK/compiler 2>/dev/null | head -60
