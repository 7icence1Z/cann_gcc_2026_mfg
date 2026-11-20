#!/bin/bash
# 43 — cannsim CLI surface
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
echo "===== cannsim --help ====="
cannsim --help 2>&1 | head -40
echo
echo "===== cannsim record --help ====="
cannsim record --help 2>&1 | head -60
echo
echo "===== cannsim report --help ====="
cannsim report --help 2>&1 | head -40
