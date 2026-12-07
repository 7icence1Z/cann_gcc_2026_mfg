#!/bin/bash
set +e
L=/workspace/devlab1/logs/bis5.log
: > $L
I=/workspace/run_9502/inst/dev1px/install/vendors/customize
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
D=/workspace/devlab1/bin/devlab1_driver
md5sum $I/op_api/lib/libcust_opapi.so >> $L
echo "== m1745 k20 n1746" >> $L
BD=40 $D 1745 20 1746 2 0.52 3 /workspace/devlab1/bins/j_1745_1746_20 fp32 0 2>&1 | grep -E '^RUN' | cut -c1-90 >> $L
echo "== m4000 k20 n2050" >> $L
BD=40 $D 4000 20 2050 2 0.52 3 /workspace/devlab1/bins/j_4000_2050_20 fp32 0 2>&1 | grep -E '^RUN' | cut -c1-90 >> $L
echo "== m15232 k16" >> $L
BD=40 $D 15232 16 1746 2 0.52 3 /workspace/devlab1/bins/i_15232_16_2_40 fp32 0 2>&1 | grep -E '^RUN' | cut -c1-90 >> $L
echo "== m15232 k20" >> $L
BD=40 $D 15232 20 1746 2 0.52 3 /workspace/devlab1/bins/i_15232_20_2_40 fp32 0 2>&1 | grep -E '^RUN' | cut -c1-90 >> $L
echo "END $(date +%H:%M:%S)" >> $L
