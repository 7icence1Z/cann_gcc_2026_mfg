#!/bin/bash
# hzk — 只构建 `pin20`（v373-ntab + host 把块数上限钉在 20），不碰真机。
set +e
if [ -z "$HZ_INSIDE" ]; then
  setsid nohup env HZ_INSIDE=1 bash /workspace/dsh/scripts/hzk_build_pin20.sh \
      > /workspace/dsh/reports/pin20.nohup 2>&1 < /dev/null &
  sleep 3; echo "kicked (detached)"; exit 0
fi
REP=/workspace/dsh/reports
PY=/usr/local/python3.12.16/bin/python3
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
: > $REP/pin20.log; exec >> $REP/pin20.log 2>&1
BASE=/workspace/dsh/variants/v373-ntab
V=/workspace/dsh/variants/pin20
echo "=== hzk build pin20 $(date -u +%H:%M:%S) ==="
rm -rf $V; mkdir -p $V/src $V/logs
cp -r $BASE/src/op_kernel $V/src/op_kernel; cp -r $BASE/src/op_host $V/src/op_host
cp $BASE/radius.json $V/radius.json 2>/dev/null
$PY - $V/src/op_host/radius.cpp <<'EOP'
import io,sys
p=sys.argv[1]
t=io.open(p,encoding='utf-8',newline='').read()
a='''        if (block_dim < 1) { block_dim = 1; }
        context->SetBlockDim(block_dim);'''
assert t.count(a)==1, t.count(a)
t=t.replace(a,'''        if (block_dim < 1) { block_dim = 1; }
        if (block_dim > 20) { block_dim = 20; }   // [PROBE pin20] 块数上限 40 -> 20
        context->SetBlockDim(block_dim);''')
io.open(p,'w',encoding='utf-8',newline='\n').write(t); print('  injected pin20 ok')
EOP
md5sum $V/src/op_kernel/radius.cpp $V/src/op_host/radius.cpp | tee $V/MD5.txt
msopgen gen -i $V/radius.json -c ai_core-ascend910b3 -f aclnn -lan cpp -out $V/proj -op Radius > $V/logs/gen.log 2>&1
cp -f $V/src/op_kernel/radius.cpp          $V/proj/op_kernel/radius.cpp
cp -f $V/src/op_kernel/radius_tiling.h     $V/proj/op_kernel/radius_tiling.h
cp -f $V/src/op_kernel/tiling_key_radius.h $V/proj/op_kernel/tiling_key_radius.h
cp -f $V/src/op_host/radius.cpp            $V/proj/op_host/radius.cpp
( cd $V/proj && timeout 900 bash build.sh > $V/logs/build.log 2>&1 ); echo "  BUILD_RC=$?"
grep -nE 'error:' $V/logs/build.log | head -3
rm -rf $V/install; mkdir -p $V/install
( cd $V && ./proj/build_out/custom_opp_openEuler_aarch64.run --quiet --nox11 --install-path=$V/install > $V/logs/install.log 2>&1 ); echo "  install rc=$?"
o=$(ls $V/install/vendors/customize/op_impl/ai_core/tbe/kernel/ascend910b/radius/*.o 2>/dev/null|head -1)
echo "  obj=$([ -n "$o" ] && stat -c%s $o || echo MISSING)"
echo "=== hzk done $(date -u +%H:%M:%S) ==="
touch $REP/pin20.done
