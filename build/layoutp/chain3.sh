set +e
S=/workspace/dsh/scripts
for V in /workspace/dsh/variants/v563-lay-novg-nig /workspace/dsh/variants/v565-lay-novg /workspace/dsh/variants/v564-lay-alwvg; do
  N=$(basename $V)
  mkdir -p $V/logs
  rm -f $V/logs/build.done
  VAR_ROOT=$V bash $S/h61_build_real.sh > $V/logs/h61.log 2>&1
  n=0
  while [ ! -f $V/logs/build.done ]; do n=$((n+1)); if [ $n -gt 120 ]; then echo "$N TIMEOUT"; break; fi; sleep 5; done
  echo "$N $(grep -E 'BUILD_RC=' $V/logs/build.log | head -1) $(grep -cE 'error:' $V/logs/build.log) errlines"
  bash $S/h64_install.sh $V > $V/logs/h64.log 2>&1
  echo "$N $(grep -E 'install rc=' $V/logs/h64.log)"
  D=$V/install/vendors/customize/op_impl/ai_core/tbe/kernel/ascend910b/radius
  md5sum $D/*.o 2>/dev/null
done
echo CHAINDONE
