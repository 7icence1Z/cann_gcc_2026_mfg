set +e
V=/workspace/dsh/variants/v566-lay-d2nig
S=/workspace/dsh/scripts
L=/workspace/dsh/lay
mkdir -p $V/logs
rm -f $V/logs/build.done
VAR_ROOT=$V bash $S/h61_build_real.sh > $V/logs/h61.log 2>&1
n=0
while [ ! -f $V/logs/build.done ]; do n=$((n+1)); if [ $n -gt 120 ]; then echo TIMEOUT; break; fi; sleep 5; done
grep -hE 'BUILD_RC=|error:' $V/logs/build.log 2>/dev/null | head -5
bash $S/h64_install.sh $V > $V/logs/h64.log 2>&1
grep -hE 'install rc=' $V/logs/h64.log
D=$V/install/vendors/customize/op_impl/ai_core/tbe/kernel/ascend910b/radius
md5sum $D/*.o | cut -c1-12,34-
# c3 形夹具
mkdir -p $L/fx_c3sh
for f in x.bin y.bin ptrx.bin ptry.bin ref.bin meta.txt; do
  g=$L/up/fx_c3sh_$f.gz
  cat $g.p* > $g; gunzip -f $g; mv ${g%.gz} $L/fx_c3sh/$f
done
echo "c3sh $(cat $L/fx_c3sh/meta.txt)"
bash $S/lay_ab.sh c3sh 3 20 v511-f2cast v566-lay-d2nig
bash $S/lay_ab.sh c4ms 3 20 v511-f2cast v566-lay-d2nig
echo D2NIGDONE
