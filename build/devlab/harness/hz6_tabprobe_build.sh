#!/bin/bash
# hz6 — 造两个"探针臂"（父 = v373-ntab），用来把**造表成本**从 c1/c3/c7 的固定开销里切出来。
#   ret0    : 进 RadiusGridScan 即 `return true;`（量 启动 + tiling + 路由 + 声明）
#   tabonly : 两张表造完之后、扫描之前 `return true;` ⇒ 差值 = 造表成本（2 x min(NB,n) 次标量 SetValue）
# 两个臂都 return，所以 launch/tiling 完全抵消；差值只含造表。
# ⚠️ 探针臂不写输出 ⇒ verify 必 FAIL，这是设计如此（**它的时间不是速度数据点**）。
set +e
if [ -z "$HZ_INSIDE" ]; then
  setsid nohup env HZ_INSIDE=1 bash /workspace/dsh/scripts/hz6_tabprobe_build.sh \
      > /workspace/dsh/reports/tabprobe.nohup 2>&1 < /dev/null &
  sleep 4
  echo "kicked (detached)"
  exit 0
fi
PY=/usr/local/python3.12.16/bin/python3
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
REP=/workspace/dsh/reports
: > $REP/tabprobe_build.log
exec >> $REP/tabprobe_build.log 2>&1
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
BASE=/workspace/dsh/variants/v373-ntab
echo "=== hz6 tabprobe build $(date -u +%H:%M:%S) ==="

mkjson() {
cat > $1/radius.json <<'EOF'
[
{ "op": "Radius",
  "input_desc": [
    {"name": "x", "param_type": "required", "format": ["ND"], "type": ["float"]},
    {"name": "y", "param_type": "required", "format": ["ND"], "type": ["float"]},
    {"name": "ptr_x", "param_type": "required", "format": ["ND"], "type": ["int64"]},
    {"name": "ptr_y", "param_type": "required", "format": ["ND"], "type": ["int64"]} ],
  "output_desc": [
    {"name": "out", "param_type": "required", "format": ["ND"], "type": ["int64"]} ] }
]
EOF
}

inject() {  # $1 = file  $2 = arm
  $PY - "$1" "$2" <<'EOP'
import io, sys
p, arm = sys.argv[1], sys.argv[2]
t = io.open(p, encoding='utf-8', newline='').read()
if arm == 'ret0':
    a = '    LocalTensor<uint8_t>  mk8 (TPosition::VECCALC, oMK,  LV_MK);'
    ins = '    return true;   // [PROBE ret0] enter-and-return: launch + tiling + routing only\n'
elif arm == 'tabonly':
    a = '    for (int64_t qbase = qs0; qbase < qs1; qbase += QM) {'
    ins = '    return true;   // [PROBE tabonly] after both index tables, before the scan\n'
else:
    sys.exit('bad arm')
n = t.count(a)
assert n == 1, 'anchor count=%d for %s' % (n, arm)
t = t.replace(a, ins + a)
io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
print('injected %s ok' % arm)
EOP
}

build_arm() {  # $1 = arm name
  local arm=$1 V=/workspace/dsh/variants/$1
  echo; echo "################## $arm ##################"
  rm -rf $V; mkdir -p $V/src $V/logs
  cp -r $BASE/src/op_kernel $V/src/op_kernel
  cp -r $BASE/src/op_host  $V/src/op_host
  inject $V/src/op_kernel/radius.cpp $arm || return 1
  md5sum $V/src/op_kernel/radius.cpp | tee $V/MD5.txt
  mkjson $V
  msopgen gen -i $V/radius.json -c ai_core-ascend910b3 -f aclnn -lan cpp -out $V/proj -op Radius > $V/logs/gen.log 2>&1
  echo "gen rc=$?"
  cp -f $V/src/op_kernel/radius.cpp          $V/proj/op_kernel/radius.cpp
  cp -f $V/src/op_kernel/radius_tiling.h     $V/proj/op_kernel/radius_tiling.h
  cp -f $V/src/op_kernel/tiling_key_radius.h $V/proj/op_kernel/tiling_key_radius.h
  cp -f $V/src/op_host/radius.cpp            $V/proj/op_host/radius.cpp
  ( cd $V/proj && timeout 900 bash build.sh > $V/logs/build.log 2>&1 )
  echo "BUILD_RC=$?"
  grep -nE 'error:|fatal' $V/logs/build.log | head -5
  find $V/proj -name 'custom_opp_*.run' | head -2
  rm -rf $V/install; mkdir -p $V/install
  ( cd $V && ./proj/build_out/custom_opp_openEuler_aarch64.run --quiet --nox11 --install-path=$V/install > $V/logs/install.log 2>&1 )
  echo "install rc=$?"
  ls -l $V/install/vendors/customize/op_impl/ai_core/tbe/kernel/ascend910b/radius/*.o 2>/dev/null | head -2
}

build_arm ret0
build_arm tabonly

echo
echo "=== 符号字节（确认 return 之后 setvalue 循环没被 DCE 掉）==="
for a in v373-ntab ret0 tabonly; do
  d=/workspace/dsh/variants/$a/install/vendors/customize/op_impl/ai_core/tbe/kernel/ascend910b/radius
  for o in $(ls $d/*.o 2>/dev/null); do
    sz=$(nm --size-sort -S -n $o 2>/dev/null | awk '{print strtonum("0x"$2)}' | sort -rn | head -1)
    echo "$a $(basename $o) entry=$sz file=$(stat -c%s $o)"
  done
done
echo "=== hz6 done $(date -u +%H:%M:%S) ==="
touch $REP/tabprobe_build.done
