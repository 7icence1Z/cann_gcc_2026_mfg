#!/bin/bash
# c2 — install wv1/wvoff, build wvu/wv64, install them.  All detached.
set +e
S=/workspace/dsh/c2
mkdir -p $S/logs
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null

install_one() {
  local NAME=$1 V=/workspace/dsh/variants/$1
  local RUN=$V/proj/build_out/custom_opp_openEuler_aarch64.run
  rm -rf $V/install; mkdir -p $V/install
  ( cd $V && "$RUN" --quiet --nox11 --install-path=$V/install ) > $S/logs/install_$NAME.log 2>&1
  echo "$NAME install rc=$? lib=$(ls -l $V/install/vendors/customize/op_api/lib/libcust_opapi.so 2>/dev/null | awk '{print $5}')" >> $S/logs/stage.progress
}

build_one() {
  local NAME=$1 V=/workspace/dsh/variants/$1 LOG=$S/logs/build_$NAME.log
  {
    echo "===== $NAME start $(date +%H:%M:%S) ====="
    rm -rf $V/src $V/proj; mkdir -p $V/src
    tar xzf $V/pkg.tar.gz -C $V/src || { echo "UNTAR FAIL"; return 1; }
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
    echo "kernel $(stat -c %s $V/proj/op_kernel/radius.cpp) B"
    cd $V/proj || { echo "NO PROJ"; return 1; }
    source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
    bash build.sh
    echo "BUILD_RC=$?"
    echo "===== $NAME end $(date +%H:%M:%S) ====="
  } > $LOG 2>&1
}

: > $S/logs/stage.progress
for N in wv1 wvoff; do install_one $N; done
for N in wvu wv64; do build_one $N; install_one $N; done
echo "STAGE ALL DONE" >> $S/logs/stage.progress
touch $S/stage_all.done
