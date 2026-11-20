#!/bin/bash
# hz2 — poll the v379-c3pack build; on success install into its own private opp dir.
set +e
V=/workspace/dsh/variants/v379-c3pack
echo "===== build state ====="
if [ -f $V/logs/build.done ]; then echo DONE; else echo RUNNING; fi
ps -ef | grep -E 'build\.sh|bisheng|cmake|make|ccec' | grep -v grep | head -4
echo "--- errors (top 15) ---"
grep -nE 'error:|Error [0-9]|undefined reference|No such file|fatal' $V/logs/build.log 2>/dev/null | head -15
echo "--- tail ---"
tail -12 $V/logs/build.log 2>/dev/null
echo "--- artifacts ---"
find $V/proj -name 'custom_opp_*.run' 2>/dev/null
grep BUILD_RC $V/logs/build.log 2>/dev/null
if [ -f $V/logs/build.done ] && [ -f $V/proj/build_out/custom_opp_openEuler_aarch64.run ]; then
  echo
  echo "===== install (private) ====="
  rm -rf $V/install; mkdir -p $V/install
  ( cd $V && ./proj/build_out/custom_opp_openEuler_aarch64.run --quiet --nox11 --install-path=$V/install > $V/logs/install.log 2>&1 )
  echo "install rc=$?"
  tail -3 $V/logs/install.log
  echo "--- key libs ---"
  for f in op_api/lib/libcust_opapi.so op_impl/ai_core/tbe/op_tiling/liboptiling.so; do
    p=$V/install/vendors/customize/$f
    [ -f "$p" ] && md5sum $p || echo "MISSING $f"
  done
  echo "--- kernel .o ---"
  ls -l $V/install/vendors/customize/op_impl/ai_core/tbe/kernel/ascend910b/radius/*.o 2>/dev/null
  echo "--- set_env ---"
  ls $V/install/vendors/customize/bin/set_env.bash 2>/dev/null || echo "no set_env.bash"
fi
