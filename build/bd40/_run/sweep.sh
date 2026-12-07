set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
R=/workspace/dsh/wr/ab
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
pn=$1
fx=$2
RND=$3
REPS=$4
LIST=$5
I2=$R/pinstall/$pn/vendors/custom
export LD_LIBRARY_PATH=$I2/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
export ASCEND_CUSTOM_OPP_PATH=$I2
D=$R/cl_${fx}_${pn}
mkdir -p $D
rm -f $D/*.log
echo "CLIFF priv=$pn fx=$fx rnd=$RND reps=$REPS md5=$(cat $R/pinstall/$pn/kernel_md5.txt)"
echo "META $(cat $R/fx_$fx/meta.txt)"
for r in $(seq 1 $RND); do
  for B in $LIST; do
    L=$D/r${r}_b${B}.log
    RADIUS_BD=$B timeout 900 $R/driver3 $R/fx_$fx $REPS > $L 2>&1
    echo "ARM r=$r B=$B rc=$? $(grep -m1 '^RUN ' $L | sed 's/ mismatches=.*//') $(grep -m1 '^TIMING ' $L)"
  done
done
echo "BDENV $(grep -h -m1 '^\[BDENV\]' $D/*.log | head -1)"
echo "CLIFF-END"
