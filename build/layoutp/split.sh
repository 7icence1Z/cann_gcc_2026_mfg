set +e
echo "=== fx_long2? ==="
ls -d /workspace/dsh/wr/ab/fx_* 2>/dev/null
ls -l /workspace/dsh/wr/ab/fx_long2 2>/dev/null
echo
echo "=== v501 vs v511 entry symbols and per-symbol code md5 ==="
for V in v501-thin v511-f2cast; do
  D=/workspace/dsh/variants/$V/install/vendors/customize/op_impl/ai_core/tbe/kernel/ascend910b/radius
  for O in $D/*.o; do
    echo "--- $V $(basename $O) $(stat -c %s $O) B"
    nm -S -n $O | grep -E ' T '
    objcopy -O binary --only-section=.text $O /tmp/t_$V.bin 2>/dev/null
    echo "    .text bytes = $(stat -c %s /tmp/t_$V.bin)"
    A=$(nm -S -n $O | awk '/ T .*_0_mix_aiv$/ {print $1" "$2}' | head -1)
    B=$(nm -S -n $O | awk '/ T .*_1_mix_aiv$/ {print $1" "$2}' | head -1)
    off0=$((16#${A%% *})); sz0=$((16#${A##* }))
    off1=$((16#${B%% *})); sz1=$((16#${B##* }))
    echo "    _0 off=$off0 sz=$sz0  _1 off=$off1 sz=$sz1"
    dd if=/tmp/t_$V.bin bs=1 skip=$off0 count=$sz0 2>/dev/null | md5sum | sed "s/^/    _0 code md5 /"
    dd if=/tmp/t_$V.bin bs=1 skip=$off1 count=$sz1 2>/dev/null | md5sum | sed "s/^/    _1 code md5 /"
  done
done
