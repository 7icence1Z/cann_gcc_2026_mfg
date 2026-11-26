#!/bin/bash
if [ "$1" != "--inner" ]; then
  mkdir -p /root/rb/reports /root/rb/bins
  setsid nohup bash "$0" --inner > /root/rb/reports/boot.nohup 2>&1 < /dev/null &
  sleep 2; echo "detached boot"; exit 0
fi
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
AH=/usr/local/Ascend/cann-9.0.0/aarch64-linux
P=/root/rb/reports/boot.progress
mkdir -p /root/rb/reports /root/rb/bins
echo "=== boot start $(date +%H:%M:%S) ===" > $P
VN=v744-celltail
V=/root/rb/inst/$VN
rm -rf $V/proj $V/logs $V/install
mkdir -p $V/logs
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
echo "msopgen: $($AH/bin/msopgen gen -i $V/radius.json -c ai_core-ascend910b2 -f aclnn -lan cpp -out $V/proj -op Radius 2>&1 | tail -2)"
echo "gen rc=$? (proj=$(ls -d $V/proj 2>/dev/null))" >> $P
cp -f $V/src/op_kernel/radius.cpp          $V/proj/op_kernel/radius.cpp
cp -f $V/src/op_kernel/radius_tiling.h     $V/proj/op_kernel/radius_tiling.h
cp -f $V/src/op_kernel/tiling_key_radius.h $V/proj/op_kernel/tiling_key_radius.h
cp -f $V/src/op_host/radius.cpp            $V/proj/op_host/radius.cpp
( cd $V/proj && bash build.sh > $V/logs/build.log 2>&1; echo "BUILD_RC=$?" >> $V/logs/build.log )
echo "build $(grep -c 'BUILD_RC=0' $V/logs/build.log) ok / $(tail -1 $V/logs/build.log)" >> $P
RUN=$(ls $V/proj/build_out/custom_opp_openEuler_aarch64.run 2>/dev/null)
if [ -n "$RUN" ]; then
  chmod +x "$RUN"
  "$RUN" --quiet --nox11 --install-path=$V/install > $V/logs/install.log 2>&1
  echo "install rc=$? so=$(ls $V/install/vendors/customize/op_api/lib/libcust_opapi.so 2>/dev/null | wc -l)" >> $P
else
  echo "NO RUN PACKAGE" >> $P
fi
echo "=== boot done $(date +%H:%M:%S) ===" >> $P
touch /root/rb/reports/boot.done
