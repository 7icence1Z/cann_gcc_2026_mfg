#!/bin/bash
# blockDim sweep for the NARROW (non-wide_axis) cells: v735 install, unchanged binary.
# Question: c1/c7 have m=75 -> host caps blockDim to 20; 40 blocks would halve the
# per-core query count (3.75 -> 1.875) at the same per-core prep cost. Does it win?
set -u
export LD_LIBRARY_PATH=/usr/local/Ascend/driver/lib64:/usr/local/Ascend/driver/lib64/common:/usr/local/Ascend/driver/lib64/driver
source /usr/local/Ascend/ascend-toolkit/set_env.sh >/dev/null 2>&1
V=/root/rb/inst/v735-qcells-ncby-n
I=$V/install/vendors/customize
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$LD_LIBRARY_PATH
exec 9>/root/rb/ab24-device.lock
flock 9

one() { # tag dt D k n m r bd
    local tag=$1 dt=$2 d=$3 k=$4 n=$5 m=$6 r=$7 bd=$8
    local B="/root/rb/bins/ab24_${tag}_${dt}_${n}_${m}_${k}_${r}"
    if [ ! -d "$B" ]; then echo "MISSING $B"; return; fi
    local out
    out=$(timeout 60 /root/rb/bin/driver2 "$m" "$k" "$n" "$d" "$r" "$bd" "$B" "$dt" 2>&1) || true
    local med=$(echo "$out" | sed -n 's/.*kernel_us[[:space:]]*median=\([0-9.]*\).*/\1/p' | head -1)
    local ok=$(echo "$out" | grep -o 'verify=[A-Z]* mismatches=[0-9]*/[0-9]*' | head -1)
    echo "bd=${bd} ${tag} r=${r} n=${n} m=${m} -> median=${med:-NA} ${ok:-NA}"
}

for bd in 20 40; do
    for r in 0.126 2; do
        one c1 fp32 3 32 447 75 "$r" "$bd"
        one c7 fp16 3 32 447 75 "$r" "$bd"
    done
done
flock -u 9
echo DONE
