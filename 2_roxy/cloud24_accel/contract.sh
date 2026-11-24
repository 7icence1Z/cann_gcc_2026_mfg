set -e
export LD_LIBRARY_PATH=/usr/local/Ascend/driver/lib64:/usr/local/Ascend/driver/lib64/common:/usr/local/Ascend/driver/lib64/driver
source /usr/local/Ascend/ascend-toolkit/set_env.sh >/dev/null 2>&1
for n in v753-batchwindow v754-densitycells; do
  V=/root/rb/inst/$n
  if [ ! -s $V/install/vendors/customize/op_api/lib/libcust_opapi.so ]; then
    run=$(find $V/proj/build_out -maxdepth 1 -name '*.run' | head -1)
    flock /root/rb/ab24-device.lock bash "$run" --quiet --nox11 --install-path="$V/install" >$V/logs/install_contract.log 2>&1
  fi
done
python3 /root/rb/bin/contract24.py v750-wholemask v754-densitycells v752-sharedcells >/root/rb/reports/contract24.log 2>&1 || rc=$?
cat /root/rb/reports/contract24.log
echo RESULT=${rc:-0}
