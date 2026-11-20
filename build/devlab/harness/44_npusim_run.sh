#!/bin/bash
# 44 — Stage 5b: run the AddCustom driver inside the camodel via `npusim record`
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
B=/workspace/dsh/builds/harness-addcustom
I=$B/install/vendors/customize
H=/workspace/dsh/harness/addcustom
source $I/bin/set_env.bash
export LD_LIBRARY_PATH=$I/op_api/lib:/usr/local/Ascend/cann-9.2.1/aarch64-linux/lib64:$LD_LIBRARY_PATH
export ASCEND_CUSTOM_OPP_PATH=$I:$ASCEND_CUSTOM_OPP_PATH
OUT=$H/simout
rm -rf $OUT && mkdir -p $OUT

cat > $H/run_once.sh <<EOF
#!/bin/bash
cd $H
$H/driver 256 1
EOF
chmod +x $H/run_once.sh

echo "===== 1. npusim record (timeout 900s) ====="
cd $H
START=$(date +%s)
timeout 900 npusim record "bash $H/run_once.sh" -s Ascend910B3 -o $OUT -g -n 0 > $OUT/record.log 2>&1
RC=$?
END=$(date +%s)
echo "npusim record rc=$RC   elapsed=$((END-START))s"
echo "--- last 40 lines of log ---"
tail -40 $OUT/record.log

echo
echo "===== 2. what got produced ====="
find $OUT -maxdepth 3 | head -60
echo "--- any instr_log / dump dirs ---"
find $OUT -name 'instr_log*' -o -name 'instr_popped_log*' -o -name '*.dump' -o -name 'dcache_log*' | head -20
echo "--- sizes ---"
du -sh $OUT/* 2>/dev/null
