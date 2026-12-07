set +e
V=/workspace/dsh/variants/v501-thin
S=/workspace/dsh/scripts
mkdir -p $V/logs
rm -f $V/logs/build.done
VAR_ROOT=$V bash $S/h61_build_real.sh > $V/logs/h61.log 2>&1
echo "h61 rc=$?"
n=0
while [ ! -f $V/logs/build.done ]; do n=$((n+1)); if [ $n -gt 200 ]; then echo TIMEOUT; break; fi; sleep 5; done
grep -E 'BUILD_RC=|error:' $V/logs/build.log | head -5
bash $S/h64_install.sh $V > $V/logs/h64.log 2>&1
grep -E 'install rc=' $V/logs/h64.log
D=$V/install/vendors/customize/op_impl/ai_core/tbe/kernel/ascend910b/radius
ls -l $D/*.o
md5sum $D/*.o
echo "=== compare with v511 ==="
D5=/workspace/dsh/variants/v511-f2cast/install/vendors/customize/op_impl/ai_core/tbe/kernel/ascend910b/radius
ls -l $D5/*.o
md5sum $D5/*.o
echo "DONE501"
