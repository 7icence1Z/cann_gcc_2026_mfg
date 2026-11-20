#!/bin/bash
# c2 — build several variant packages sequentially (unpack + msopgen + drop 4 files + build.sh),
#       all detached, so the port proxy never waits on a long build.
#       usage (env): NAMES="wv1 wvoff"
set +e
S=/workspace/dsh/c2
mkdir -p $S/logs
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
NAMES=${NAMES:-"wv1 wvoff"}

build_one() {
  local NAME=$1
  local V=/workspace/dsh/variants/$NAME
  local LOG=$S/logs/build_$NAME.log
  {
    echo "===== $NAME start $(date +%H:%M:%S) ====="
    rm -rf $V/src $V/proj
    mkdir -p $V/src
    tar xzf $V/pkg.tar.gz -C $V/src || { echo "UNTAR FAIL"; return 1; }
    find $V/src -type f | sort
    md5sum $V/src/op_kernel/radius.cpp | tee $V/MD5.txt
    cat > $V/radius.json <<'EOF'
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
    msopgen gen -i $V/radius.json -c ai_core-ascend910b3 -f aclnn -lan cpp -out $V/proj -op Radius > $V/gen.log 2>&1
    echo "gen rc=$?"
    cp -f $V/src/op_kernel/radius.cpp          $V/proj/op_kernel/radius.cpp
    cp -f $V/src/op_kernel/radius_tiling.h     $V/proj/op_kernel/radius_tiling.h
    cp -f $V/src/op_kernel/tiling_key_radius.h $V/proj/op_kernel/tiling_key_radius.h
    cp -f $V/src/op_host/radius.cpp            $V/proj/op_host/radius.cpp
    for f in op_kernel/radius.cpp op_kernel/radius_tiling.h op_host/radius.cpp; do
      echo "  $f $(stat -c %s $V/proj/$f) B"
    done
    cd $V/proj || { echo "NO PROJ"; return 1; }
    source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
    bash build.sh
    echo "BUILD_RC=$?"
    find $V/proj -name 'custom_opp_*.run'
    echo "===== $NAME end $(date +%H:%M:%S) ====="
  } > $LOG 2>&1
  echo "$NAME done rc=$? $(date +%H:%M:%S)" >> $S/logs/build_all.progress
}

: > $S/logs/build_all.progress
for N in $NAMES; do
  build_one $N
  touch $S/logs/build_$N.done
done
echo "ALL DONE" >> $S/logs/build_all.progress
touch $S/build_all.done
