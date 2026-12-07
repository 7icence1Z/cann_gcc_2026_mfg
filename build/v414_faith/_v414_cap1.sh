#!/bin/bash
# _v414_cap1.sh  <ds c4|c5> <tag r0002|r0020>  — run ONE cell, then dump o0 vs ref
set +e
B=/workspace/dsh/builds/v414-faith
H=/workspace/dsh/harness/v414-faith
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
I=$B/install/vendors/customize
DS=$1
TAG=$2
source /usr/local/Ascend/ascend-toolkit/set_env.sh
source "$I/bin/set_env.bash"
export LD_LIBRARY_PATH="$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH"
export ASCEND_CUSTOM_OPP_PATH="$I:$ASCEND_CUSTOM_OPP_PATH"
"$H/driver" "$H/data_$DS" "$TAG" 1 1
echo "driver rc=$?"
cp -f "$H/data_$DS/cap_A_o0.bin" "$H/cap1_o0.bin"
python3 "$H/dump_o0.py" "$H/cap1_o0.bin" "$H/data_$DS/ref_$TAG.bin" 190 64
