#!/bin/bash
# h9h — 构建实验 L 的两个体积砝码臂（B: 执行符号内部 / C: 独立 noinline 符号）
# 不改仓、不占设备锁。产物：/workspace/dsh/variants/mirror{B,C}/{src,proj,install,logs}
set +e
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
REP=/workspace/dsh/reports
PY=/usr/local/python3.12.16/bin/python3
N=${N:-1800}
echo "=== h9h start $(date -u +%H:%M:%S)  N=$N ==="
: > $REP/mirror_build.log
exec >> $REP/mirror_build.log 2>&1

mkjson() {
cat > $1/radius.json <<'EOF'
[
{
  "op": "Radius",
  "input_desc": [
    {"name": "x",     "param_type": "required", "format": ["ND"], "type": ["float"]},
    {"name": "y",     "param_type": "required", "format": ["ND"], "type": ["float"]},
    {"name": "ptr_x", "param_type": "required", "format": ["ND"], "type": ["int64"]},
    {"name": "ptr_y", "param_type": "required", "format": ["ND"], "type": ["int64"]}
  ],
  "output_desc": [
    {"name": "out", "param_type": "required", "format": ["ND"], "type": ["int64"]}
  ]
}
]
EOF
}

for arm in mirrorB mirrorC; do
  V=/workspace/dsh/variants/$arm
  echo
  echo "################## $arm ##################"
  rm -rf $V; mkdir -p $V/logs
  cp -r /workspace/dsh/variants/v373-ntab/src $V/src
  A=${arm#mirror}
  $PY /workspace/dsh/scripts/h9g_mkballast.py $V/src/op_kernel/radius.cpp $V/src/op_kernel/radius.cpp.tmp $A $N || { echo "PATCH FAIL"; continue; }
  mv $V/src/op_kernel/radius.cpp.tmp $V/src/op_kernel/radius.cpp
  md5sum $V/src/op_kernel/radius.cpp | tee $V/MD5.txt
  mkjson $V
  msopgen gen -i $V/radius.json -c ai_core-ascend910b3 -f aclnn -lan cpp -out $V/proj -op Radius > $V/logs/gen.log 2>&1
  echo "gen rc=$?"
  cp -f $V/src/op_kernel/radius.cpp          $V/proj/op_kernel/radius.cpp
  cp -f $V/src/op_kernel/radius_tiling.h     $V/proj/op_kernel/radius_tiling.h
  cp -f $V/src/op_kernel/tiling_key_radius.h $V/proj/op_kernel/tiling_key_radius.h
  cp -f $V/src/op_host/radius.cpp            $V/proj/op_host/radius.cpp
  cd $V/proj || continue
  source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
  echo "--- build ---"
  timeout 900 bash build.sh > $V/logs/build.log 2>&1
  echo "BUILD_RC=$?"
  tail -4 $V/logs/build.log
  echo "--- kernel .o ---"
  find $V/proj -name 'Radius_*.o' | sort
  cd /
done

echo
echo "=== 符号字节（相对 v373 的扰动幅度）==="
dump() {
  local tag=$1 o=$2
  [ -f "$o" ] || { echo "$tag: NO .o"; return; }
  echo "--- $tag  $(basename $o)  file=$(stat -c%s $o) B ---"
  nm --size-sort -S -n "$o" 2>/dev/null | awk '{printf "%9d  %s %s\n", strtonum("0x"$2), $3, $4}' | sort -rn | head -6
}
dump v373 $(ls /workspace/dsh/variants/v373-ntab/proj/build_out/*/*/kernel/ascend910b/radius/Radius_*_0.o 2>/dev/null | head -1)
for arm in mirrorB mirrorC; do
  o=$(find /workspace/dsh/variants/$arm/proj -name 'Radius_*_0.o' 2>/dev/null | head -1)
  dump $arm "$o"
done
echo
echo "=== 装机 ==="
for arm in mirrorB mirrorC; do
  echo "--- install $arm ---"
  bash /workspace/dsh/scripts/h64_install.sh /workspace/dsh/variants/$arm 2>&1 | tail -8
done
echo "=== h9h done $(date -u +%H:%M:%S) ==="
touch $REP/mirror_build.done
