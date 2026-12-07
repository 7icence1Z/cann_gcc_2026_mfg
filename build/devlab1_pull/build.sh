#!/bin/bash
# build.sh <srcdir> <tag>   e.g. build.sh /workspace/run_9502/v2125 v2125
set +e
SRC=${1:-/workspace/run_9502/src}
TAG=${2:-v2136}
R=/workspace/run_9502
V=$R/inst/$TAG
SOC=ai_core-ascend910b3
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
P=$R/logs/build_$TAG.progress
mkdir -p $R/logs $V/logs
echo "=== build $TAG from $SRC  $(date +%H:%M:%S) ===" > $P
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
md5sum $SRC/op_kernel/radius.cpp $SRC/op_host/radius.cpp >> $P
rm -rf $V/proj
$AH/bin/msopgen gen -i $R/radius.json -c $SOC -f aclnn -lan cpp -out $V/proj -op Radius > $V/logs/gen.log 2>&1
echo "gen rc=$?" >> $P
cp -f $SRC/op_kernel/radius.cpp           $V/proj/op_kernel/radius.cpp
cp -f $SRC/op_kernel/radius_tiling.h      $V/proj/op_kernel/radius_tiling.h
cp -f $SRC/op_kernel/tiling_key_radius.h  $V/proj/op_kernel/tiling_key_radius.h
cp -f $SRC/op_host/radius.cpp             $V/proj/op_host/radius.cpp
cd $V/proj
bash build.sh > $V/logs/build.log 2>&1
echo "BUILD_RC=$?" >> $P
RUNPKG=$V/proj/build_out/custom_opp_openEuler_aarch64.run
ls -l $RUNPKG >> $P 2>&1
$RUNPKG --quiet --nox11 --install-path=$V/install > $V/logs/inst.log 2>&1
echo "INSTALL_RC=$?" >> $P
md5sum $V/install/vendors/customize/op_api/lib/libcust_opapi.so >> $P 2>&1
echo "=== build $TAG end $(date +%H:%M:%S) ===" >> $P
touch $R/logs/build_$TAG.done
