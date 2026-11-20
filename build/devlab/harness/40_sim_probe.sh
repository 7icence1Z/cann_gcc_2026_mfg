#!/bin/bash
# 40 — Stage 5 recon: is there a cycle-accurate model (camodel) that can run our
# kernel and hand `msopgen sim` a dump?
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
VER=/usr/local/Ascend/cann-9.2.1/aarch64-linux
MS=/usr/local/Ascend/cann-9.2.1/python/site-packages/msopgen

echo "===== 1. simulator tree ====="
find $VER/tools/simulator -maxdepth 3 2>/dev/null | head -40
echo "--- any camodel libs ---"
find /usr/local/Ascend -maxdepth 6 -name '*camodel*' -o -maxdepth 6 -name '*ca_model*' 2>/dev/null | head -20

echo
echo "===== 2. cannsim package ====="
python3 -c 'import cannsim,os;print(os.path.dirname(cannsim.__file__))' 2>/dev/null
CS=$(python3 -c 'import cannsim,os;print(os.path.dirname(cannsim.__file__))' 2>/dev/null)
ls $CS 2>/dev/null | head -20
python3 -m cannsim --help 2>&1 | head -25

echo
echo "===== 3. msopgen simulator source: what dump layout does it expect? ====="
ls $MS/simulator
head -80 $MS/simulator/simulator.py 2>/dev/null
