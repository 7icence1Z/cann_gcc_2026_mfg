
set -eo pipefail
exec 9>/root/rb/ab24-device.lock
flock -x 9
export LD_LIBRARY_PATH=/usr/local/Ascend/driver/lib64:/usr/local/Ascend/driver/lib64/common:/usr/local/Ascend/driver/lib64/driver
source /usr/local/Ascend/ascend-toolkit/set_env.sh >/dev/null 2>&1
save_ld=$LD_LIBRARY_PATH
S=/root/rb/bin
V=/root/rb/inst/v754-densitycells
if ! [ -f "$V/install/vendors/customize/op_api/lib/libcust_opapi.so" ]; then
  run=$(find "$V/proj/build_out" -maxdepth 1 -name '*.run' | head -1)
  test -f "$run"
  bash "$run" --quiet --nox11 --install-path="$V/install" > "$V/logs/install_ab.log" 2>&1
fi
while read tag dt d k n m rad; do
  B=/root/rb/bins/ab24_${tag}_${dt}_${n}_${m}_${k}_${rad}
  if ! [ -s "$B/ref.bin" ]; then
    mkdir -p "$B"
    if [[ $tag == cluster ]]; then
      python3 "$S/cluster24.py" "$B"
    elif [[ $tag == *batch ]]; then
      python3 "$S/batch24.py" "$tag" "$dt" "$rad" "$B"
    else
      python3 "$S/oracle_x.py" "$m" "$k" "$n" "$d" "$rad" "$B" "$dt"
    fi
  fi
  test "$(cat "$B/r.txt")" = "$rad"
  for variant in v750-wholemask v754-densitycells v754-densitycells v750-wholemask; do
    I=/root/rb/inst/$variant/install/vendors/customize
    export ASCEND_CUSTOM_OPP_PATH=$I
    export LD_LIBRARY_PATH=$I/op_api/lib:/usr/local/Ascend/cann-9.0.0/aarch64-linux/lib64:$save_ld
    rc=0
    driver=driver2
    if [[ $tag == *batch ]]; then driver=driver24; fi
    line=$(timeout 40s "$S/$driver" "$m" "$k" "$n" "$d" "$rad" 40 "$B" "$dt" 2>&1) || rc=$?
    printf '%s %s %s\n%s\n' "$tag" "$rad" "$variant" "$line"
    if ! [[ $rc == 0 && "$line" == *"rc=0 verify=PASS mismatches=0/"* && "$line" =~ kernel_us[[:space:]]median=[0-9]+\.[0-9]+ ]]; then
      bad=1
    fi
  done
done <<'SHAPES'
c3h fp16 2 64 16384 1500 0.1
c3h fp16 2 64 16384 1500 0.126
c3h fp16 2 64 16384 1500 2
c3f fp32 2 64 16384 1500 0.1
c3f fp32 2 64 16384 1500 0.126
c3f fp32 2 64 16384 1500 2
c6s fp32 2 32 2048 16000 0.1
c6s fp32 2 32 2048 16000 0.126
c6s fp32 2 32 2048 16000 2
c6l fp32 2 32 6144 16000 0.1
c6l fp32 2 32 6144 16000 0.126
c6l fp32 2 32 6144 16000 2
SHAPES
exit ${bad:-0}

