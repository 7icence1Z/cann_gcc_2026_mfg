#!/bin/bash
# hzc — 建 probe3 的 6 个臂（父 = v373-ntab）：
#   p0proc : Process() 第一行就 return   ⇒ 框架 prologue + GET_TILING_DATA + Init/SetTiling
#   p1disp : 段划分算完之后、派发 RadiusRunSegs 之前 return ⇒ 我们自己的 td_ 解码 + 分段算术
#   bdN    : ret0 内核（进 RadiusGridScan 即 return）+ host 把 SetBlockDim 钉成 N
# 全部是 tmp 变体，**不进 ops/**。
set +e
if [ -z "$HZ_INSIDE" ]; then
  setsid nohup env HZ_INSIDE=1 bash /workspace/dsh/scripts/hzc_build_probe3.sh \
      > /workspace/dsh/reports/probe3_build.nohup 2>&1 < /dev/null &
  sleep 4
  echo "kicked (detached)"
  exit 0
fi
PY=/usr/local/python3.12.16/bin/python3
REP=/workspace/dsh/reports
: > $REP/probe3_build.log
exec >> $REP/probe3_build.log 2>&1
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
BASE=/workspace/dsh/variants/v373-ntab
echo "=== hzc build probe3 $(date -u +%H:%M:%S) ==="

mkjson() { cat > $1/radius.json <<'EOF'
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

inj() {  # $1 file  $2 arm  $3 kind(source|host)  $4 pin
  $PY - "$1" "$2" "$3" "$4" <<'EOP'
import io, sys
p, arm, kind, pin = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
t = io.open(p, encoding='utf-8', newline='').read()
if kind == 'source':
    anchors = {
      'p0proc': ('    const int64_t m = static_cast<int64_t>(td_.m);',
                 '    return;   // [PROBE p0proc] top of Process(): framework prologue + tiling decode only\n'),
      'p1disp': ('    const bool fp16 = (td_.isFp16 != 0u);',
                 '    return;   // [PROBE p1disp] after all segment arithmetic, before RadiusRunSegs\n'),
      'ret0':   ('    LocalTensor<uint8_t>  mk8 (TPosition::VECCALC, oMK,  LV_MK);',
                 '    return true;   // [PROBE ret0] inside RadiusGridScan, after the UB gate\n'),
    }
    a, ins = anchors[arm]
    n = t.count(a)
    assert n == 1, 'anchor count=%d for %s' % (n, arm)
    t = t.replace(a, ins + a)
elif kind == 'host':
    a = '        context->SetBlockDim(block_dim);'
    assert t.count(a) == 1, 'host anchor count=%d' % t.count(a)
    t = t.replace(a, '        context->SetBlockDim(%su);   // [PROBE bd] pinned core count\n' % pin)
io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
print('injected %s/%s ok' % (arm, kind))
EOP
}

build_arm() {  # $1 name  $2 kernel-arm  $3 hostpin(empty=none)
  local name=$1 karm=$2 pin=$3 V=/workspace/dsh/variants/$1
  echo; echo "################## $name (kernel=$karm hostpin=${pin:-none}) ##################"
  rm -rf $V; mkdir -p $V/src $V/logs
  cp -r $BASE/src/op_kernel $V/src/op_kernel
  cp -r $BASE/src/op_host  $V/src/op_host
  inj $V/src/op_kernel/radius.cpp $karm source "" || return 1
  if [ -n "$pin" ]; then inj $V/src/op_host/radius.cpp $name host "$pin" || return 1; fi
  md5sum $V/src/op_kernel/radius.cpp $V/src/op_host/radius.cpp | sed 's#^#  #' | tee $V/MD5.txt
  mkjson $V
  msopgen gen -i $V/radius.json -c ai_core-ascend910b3 -f aclnn -lan cpp -out $V/proj -op Radius > $V/logs/gen.log 2>&1
  echo "  gen rc=$?"
  cp -f $V/src/op_kernel/radius.cpp          $V/proj/op_kernel/radius.cpp
  cp -f $V/src/op_kernel/radius_tiling.h     $V/proj/op_kernel/radius_tiling.h
  cp -f $V/src/op_kernel/tiling_key_radius.h $V/proj/op_kernel/tiling_key_radius.h
  cp -f $V/src/op_host/radius.cpp            $V/proj/op_host/radius.cpp
  ( cd $V/proj && timeout 900 bash build.sh > $V/logs/build.log 2>&1 )
  echo "  BUILD_RC=$?"
  grep -nE 'error:|fatal' $V/logs/build.log | head -3
  rm -rf $V/install; mkdir -p $V/install
  ( cd $V && ./proj/build_out/custom_opp_openEuler_aarch64.run --quiet --nox11 --install-path=$V/install > $V/logs/install.log 2>&1 )
  echo "  install rc=$?"
  local o=$(ls $V/install/vendors/customize/op_impl/ai_core/tbe/kernel/ascend910b/radius/*.o 2>/dev/null | head -1)
  [ -n "$o" ] && echo "  obj=$(basename $o) size=$(stat -c%s $o)"
}

build_arm p0proc p0proc ""
build_arm p1disp p1disp ""
build_arm bd1    ret0   1
build_arm bd8    ret0   8
build_arm bd20   ret0   20
build_arm bd40   ret0   40

echo; echo "=== 符号字节（确认 return 真的把后面的代码切掉了）==="
for a in v373-ntab ret0 tabonly p0proc p1disp bd1 bd20 bd40; do
  d=/workspace/dsh/variants/$a/install/vendors/customize/op_impl/ai_core/tbe/kernel/ascend910b/radius
  o=$(ls $d/*.o 2>/dev/null | head -1)
  [ -n "$o" ] && echo "  $a obj=$(stat -c%s $o) entry=$(nm --size-sort -S -n $o 2>/dev/null | awk '{print $2}' | sort -u | tail -1)"
done
echo "=== hzc done $(date -u +%H:%M:%S) ==="
touch $REP/probe3_build.done
