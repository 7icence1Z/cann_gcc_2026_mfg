#!/bin/bash
# 42 — Stage 5: how is the instr dump turned on? (cannsim CLI + camodel config)
set +e
VER=/usr/local/Ascend/cann-9.2.1/aarch64-linux
CS=/usr/local/Ascend/cann-9.2.1/python/site-packages/cannsim

echo "===== 1. cannsim tree ====="
find $CS -maxdepth 2 -type f -name '*.py' | head -30
echo "--- console entry points ---"
grep -rn 'console_scripts' -A6 /usr/local/Ascend/cann-9.2.1/python/site-packages/cannsim-0.1.0.dist-info/entry_points.txt 2>/dev/null
cat /usr/local/Ascend/cann-9.2.1/python/site-packages/cannsim-0.1.0.dist-info/entry_points.txt 2>/dev/null

echo
echo "===== 2. cannsim main.py argparse ====="
sed -n '1,80p' $CS/main.py

echo
echo "===== 3. who writes instr_log / dump dirs? ====="
grep -rln 'instr_log\|instr_popped_log' $CS /usr/local/Ascend/cann-9.2.1/python/site-packages/msopgen 2>/dev/null | head
echo "--- camodel config.json ---"
cat $VER/simulator/dav_2201/lib/config.json
echo "--- conf/release_config.json ---"
cat $VER/simulator/dav_2201/conf/release_config.json 2>/dev/null | head -40

echo
echo "===== 4. does camodel look for a dump-enable env/config? ====="
strings -a $VER/simulator/dav_2201/lib/libpem_davinci.so 2>/dev/null | grep -iE 'instr_log|instr_popped|^dump|dump_' | sort -u | head -20
strings -a $VER/simulator/dav_2201/lib/libruntime_camodel.so 2>/dev/null | grep -iE 'instr_log|instr_popped' | sort -u | head -10
