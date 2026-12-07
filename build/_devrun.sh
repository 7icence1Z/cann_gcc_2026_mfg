set -eo pipefail
V=/root/rb/inst/v777-probe-adds
mkdir -p "$V/logs"
export LD_LIBRARY_PATH=/usr/local/Ascend/driver/lib64:/usr/local/Ascend/driver/lib64/common:/usr/local/Ascend/driver/lib64/driver
source /usr/local/Ascend/ascend-toolkit/set_env.sh >/dev/null 2>&1
echo "[1/3] install"
if ! test -f "$V/install/vendors/customize/op_api/lib/libcust_opapi.so"; then
    run=$(find "$V/proj/build_out" -maxdepth 1 -name '*.run' -print -quit)
    flock /root/rb/ab24-device.lock bash "$run" --quiet --nox11 --install-path="$V/install" >"$V/logs/install.log" 2>&1
fi
I=$V/install/vendors/customize
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$LD_LIBRARY_PATH
B=/root/rb/bins/ab24_c4_fp32_20000_6000_64_0.126
echo "[2/3] r=$(cat $B/r.txt 2>/dev/null)"
echo "[3/3] driver27 6000 64 20000 2 $(cat $B/r.txt) 3 $B fp32"
flock /root/rb/ab24-device.lock timeout 300 /root/rb/bin/driver27 6000 64 20000 2 $(cat $B/r.txt) 3 "$B" fp32
echo "DEV_RC=$?"
