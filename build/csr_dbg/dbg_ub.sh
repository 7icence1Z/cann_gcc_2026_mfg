#!/bin/bash
set +e
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
echo "== TOTAL_UB_SIZE define =="
grep -rn "define TOTAL_UB_SIZE\|TOTAL_UB_SIZE =" $AH/ascendc/include/ 2>/dev/null | head -10
echo "== platform config location =="
ls -d /usr/local/Ascend/cann-9.2.1/*/data/platform_config 2>/dev/null
find /usr/local/Ascend/cann-9.2.1 -maxdepth 4 -name "ascend910b*.ini" 2>/dev/null | head -20
echo "== find any platform ini =="
find /usr/local/Ascend/cann-9.2.1 -maxdepth 5 -name "*.ini" -path "*platform*" 2>/dev/null | head -20
echo "== compiler data dir =="
ls /usr/local/Ascend/cann-9.2.1/compiler/data 2>/dev/null | head -20
