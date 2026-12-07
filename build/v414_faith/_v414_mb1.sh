#!/bin/bash
# _v414_mb1.sh — single-batch control for the mb cell.
# Same x.bin/y.bin as data_mb, only the ptr arrays change to [0,n] / [0,m]
# => bx = by = 1 => v373's seg gate CLOSES.  If the mb output differs from this
# one, the batched path really opened (and this run is also a full-scan golden
# check at n = 4093).
set +e
H=/workspace/dsh/harness/v414-faith
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
I=/workspace/dsh/builds/v414-faith/install/vendors/customize
source /usr/local/Ascend/ascend-toolkit/set_env.sh
source "$I/bin/set_env.bash"
export LD_LIBRARY_PATH="$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH"
export ASCEND_CUSTOM_OPP_PATH="$I:$ASCEND_CUSTOM_OPP_PATH"
rm -rf "$H/data_mb1"
cp -r "$H/data_mb" "$H/data_mb1"
python3 "$H/_v414_mb1_meta.py" "$H/data_mb1" > "$H/mb1.log" 2>&1
"$H/driver" "$H/data_mb1" r0020 1 5 >> "$H/mb1.log" 2>&1
echo "driver rc=$?" >> "$H/mb1.log"
grep -E "CAP arm=A|RESULT" "$H/mb1.log" >> "$H/mb1.log" 2>&1
tail -4 "$H/mb1.log"
