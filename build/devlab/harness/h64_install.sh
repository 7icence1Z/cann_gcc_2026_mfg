#!/bin/bash
# h64 — install a built variant into its OWN private opp dir and print the library md5s.
set +e
V=${1:-/workspace/dsh/variants/v373-ntab}
RUN=$(ls $V/proj/build_out/custom_opp_openEuler_aarch64.run 2>/dev/null)
echo "run pkg: $RUN"
rm -rf $V/install
mkdir -p $V/install
cd $V
"$RUN" --quiet --nox11 --install-path=$V/install > $V/logs/install.log 2>&1
echo "install rc=$?"
tail -3 $V/logs/install.log
echo "--- installed tree ---"
find $V/install -maxdepth 3 -type d | sort | head -12
echo "--- key .so md5 ---"
for f in op_api/lib/libcust_opapi.so op_impl/ai_core/tbe/op_tiling/liboptiling.so op_impl/ai_core/tbe/op_tiling/lib/linux/aarch64/libcust_opmaster_rt2.0.so op_proto/lib/linux/aarch64/libcust_opsproto_rt2.0.so; do
  p=$V/install/vendors/customize/$f
  [ -f "$p" ] && echo "$(md5sum $p)" || echo "MISSING $f"
done
echo "--- kernel .o ---"
ls -l $V/install/vendors/customize/op_impl/ai_core/tbe/kernel/ascend910b/radius/*.o 2>/dev/null
echo "--- set_env ---"
ls $V/install/vendors/customize/bin/set_env.bash 2>/dev/null || echo "no set_env.bash"
