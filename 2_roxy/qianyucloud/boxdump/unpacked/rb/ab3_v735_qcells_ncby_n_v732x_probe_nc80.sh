set +e
export LD_LIBRARY_PATH=/usr/local/Ascend/driver/lib64:/usr/local/Ascend/driver/lib64/common:/usr/local/Ascend/driver/lib64/driver
source /usr/local/Ascend/ascend-toolkit/set_env.sh >/dev/null 2>&1
CANNLIB=/usr/local/Ascend/cann-9.0.0/aarch64-linux/lib64
BD=/root/rb/bins/ab24_c5_fp16_61440_5100_64_0.126
RF=$(cat $BD/r.txt 2>/dev/null)
echo "fixture=ab24_c5_fp16_61440_5100_64_0.126 r=$RF m=5100 K=64 n=61440 D=3 reps=20 dtype=fp16"
for VN in v735-qcells-ncby-n v732x-probe-nc80 v735-qcells-ncby-n; do
  V=/root/rb/inst/$VN
  mkdir -p "$V/logs"
  if ! test -f "$V/install/vendors/customize/op_api/lib/libcust_opapi.so"; then
    run=$(find "$V/proj/build_out" -maxdepth 1 -name '*.run' -print -quit)
    if [ -n "$run" ]; then
      chmod +x "$run"
      flock /root/rb/ab24-device.lock bash "$run" --quiet --nox11 --install-path="$V/install" >"$V/logs/install.log" 2>&1
      echo "  install $VN rc=$?"
    else
      echo "  MISSING RUN $VN"; continue
    fi
  fi
  I=$V/install/vendors/customize
  export ASCEND_CUSTOM_OPP_PATH=$I
  export LD_LIBRARY_PATH=$I/op_api/lib:$CANNLIB:$LD_LIBRARY_PATH
  res=$(flock /root/rb/ab24-device.lock /root/rb/bin/driver3 5100 64 61440 3 $RF 20 "$BD" fp16 2>&1 | tr '\n' ' ')
  echo "  $VN :: $(echo "$res" | sed 's/  */ /g' | grep -o 'rc=[0-9-]*.*median=[0-9.]*' | head -1)"
  case "$res" in *507015*|*"vec error"*) echo "     ^^ RE" ;; esac
done
echo "=== ab3 done ==="

