#!/bin/bash
# 45 — is there a runnable camodel binary for dav_2201 (910B) that emits instr dumps?
set +e
VER=/usr/local/Ascend/cann-9.2.1/aarch64-linux
MS=/usr/local/Ascend/cann-9.2.1/python/site-packages/msopgen
CS=/usr/local/Ascend/cann-9.2.1/python/site-packages/cannsim

echo "===== 1. simulator/bin ====="
ls -la $VER/simulator/bin
echo "--- executables under simulator (depth 4) ---"
find $VER/simulator -maxdepth 4 -type f -perm -u+x 2>/dev/null | head -30

echo
echo "===== 2. what does ktest mode invoke? ====="
grep -rn "camodel\|'sim'\|\"sim\"\|./sim" $CS/core/record/*.py 2>/dev/null | head -25

echo
echo "===== 3. msopgen sim: how does it read cycles? ====="
grep -rn "CYCLE\|cycles" $MS/simulator/*.py 2>/dev/null | head -20
echo "--- instr_dump_parser head ---"
sed -n '1,60p' $MS/simulator/instr_dump_parser.py

echo
echo "===== 4. dav_2201 conf ====="
find $VER/simulator/dav_2201 -maxdepth 2 -type f | head -20
cat $VER/simulator/dav_2201/conf/*.json 2>/dev/null | head -40
