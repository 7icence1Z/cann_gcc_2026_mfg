#!/bin/bash
# p6 — v435-pretable 真机编译闸（host + kernel 全量），外加一个"容量读数"探针臂 v435cap。
#   v435-pretable : 交付包本体（host 抬高注册容量 + 发布表；kernel 一次 DataCopy）
#   v435cap       : 同一份源码 + TilingFunc 里一行 fprintf(stderr) 打印 cap/dsize/prefix-eq/qblk
set +e
if [ -z "$PT_INSIDE" ]; then
  setsid nohup env PT_INSIDE=1 bash /workspace/dsh/scripts/p6_build.sh \
      > /workspace/dsh/reports/pretable.nohup 2>&1 < /dev/null &
  sleep 3; echo "kicked (detached)"; exit 0
fi
REP=/workspace/dsh/reports
PY=/usr/local/python3.12.16/bin/python3
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
: > $REP/pretable.log
exec >> $REP/pretable.log 2>&1
echo "=== p6 pretable build $(date -u +%H:%M:%S) ==="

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

build_one() {  # $1 = variant dir (src already in place)
  local V=$1
  mkjson $V
  msopgen gen -i $V/radius.json -c ai_core-ascend910b3 -f aclnn -lan cpp -out $V/proj -op Radius > $V/logs/gen.log 2>&1
  echo "  gen rc=$?"
  cp -f $V/src/op_kernel/radius.cpp          $V/proj/op_kernel/radius.cpp
  cp -f $V/src/op_kernel/radius_tiling.h     $V/proj/op_kernel/radius_tiling.h
  cp -f $V/src/op_kernel/tiling_key_radius.h $V/proj/op_kernel/tiling_key_radius.h
  cp -f $V/src/op_host/radius.cpp            $V/proj/op_host/radius.cpp
  ( cd $V/proj && timeout 1200 bash build.sh > $V/logs/build.log 2>&1 )
  echo "  BUILD_RC=$?"
  grep -nE 'error:|fatal error' $V/logs/build.log | head -8
  rm -rf $V/install; mkdir -p $V/install
  ( cd $V && ./proj/build_out/custom_opp_openEuler_aarch64.run --quiet --nox11 --install-path=$V/install > $V/logs/install.log 2>&1 )
  echo "  install rc=$?"
  echo "  --- .o ---"
  for o in $(ls $V/install/vendors/customize/op_impl/ai_core/tbe/kernel/ascend910b/radius/*.o 2>/dev/null); do
    echo "    $(basename $o) $(stat -c%s $o) B md5=$(md5sum $o | cut -c1-32)"
  done
  echo "  --- host libs ---"
  ls -l $V/install/vendors/customize/op_api/lib/libcust_opapi.so 2>/dev/null | awk '{print "    opapi", $5}'
  ls -l $V/install/vendors/customize/op_impl/ai_core/tbe/*.so 2>/dev/null | awk '{print "    "$9, $5}'
}

echo
echo "############ 1. v435-pretable ############"
V=/workspace/dsh/variants/v435-pretable
echo "  src md5:"; md5sum $V/src/op_host/radius.cpp $V/src/op_kernel/*.cpp $V/src/op_kernel/*.h | sed 's/^/    /'
build_one $V
echo "  --- 容量注册常量在哪（host 目标里应当看到 8256 立即数）---"
grep -rn "OP_TILING_LIB" $V/logs/build.log | head -3
obj=$(ls $V/install/vendors/customize/op_impl/ai_core/tbe/*.so 2>/dev/null | head -1)
echo "  tiling so = $obj"
[ -n "$obj" ] && objdump -d --no-show-raw-insn "$obj" 2>/dev/null | grep -nE 'mov[z]?[ \t]+(w|x)[0-9]+, #0x(800|2040)' | head -10

echo
echo "############ 2. v435cap（容量读数探针）############"
C=/workspace/dsh/variants/v435cap
rm -rf $C; mkdir -p $C/src $C/logs
cp -r $V/src/op_kernel $C/src/op_kernel
cp -r $V/src/op_host  $C/src/op_host
$PY - $C/src/op_host/radius.cpp <<'EOP'
import io, sys
p = sys.argv[1]
t = io.open(p, encoding='utf-8', newline='').read()
a = '        // 查询是唯一的并行轴 '
assert t.count(a) == 1, t.count(a)
ins = ('        { auto *_raw = context->GetRawTilingData();\n'
       '          fprintf(stderr, "[PRETABLE] cap=%zu dsize=%zu prefixeq=%d qblk=0x%x n=%u d=%u k=%u\\n",\n'
       '                  _raw->GetCapacity(), _raw->GetDataSize(),\n'
       '                  (int)(reinterpret_cast<uint8_t*>(_raw->GetData()) == reinterpret_cast<uint8_t*>(tiling)),\n'
       '                  (unsigned)tiling->qblk, (unsigned)n, (unsigned)d, (unsigned)k); }\n')
t = t.replace(a, ins + a)
t = t.replace('#include "register/op_def_registry.h"', '#include "register/op_def_registry.h"\n#include <cstdio>', 1)
io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
print('  injected cap probe ok')
EOP
build_one $C

echo
echo "=== p6 done $(date -u +%H:%M:%S) ==="
touch $REP/pretable.done
