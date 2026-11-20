#!/bin/bash
# r4 — poll the r3 chain (dt0a / dt0b / v380-notab) and show errors + install state.
set +e
R=/workspace/dsh/variants
echo "=== flags ==="
[ -f $R/r3.done ] && echo "r3.done YES" || echo "r3.done NO"
echo "--- stamps ---"; cat $R/r3.stamps 2>/dev/null
echo "--- procs ---"; ps -ef | grep -E 'build\.sh|ccec|bisheng|cmake|make' | grep -v grep | head -3
for v in dt0a dt0b v380-notab; do
  V=$R/$v
  echo
  echo "=== $v ==="
  if [ -f $V/logs/build.log ]; then
    echo "BUILD: $(grep -o 'BUILD_RC=[0-9-]*' $V/logs/build.log | tail -1)  size=$(stat -c %s $V/logs/build.log)"
    grep -nE 'error:|Error [0-9]+|undefined reference|No such file|fatal error' $V/logs/build.log | head -6
    echo "artifacts: $(find $V/proj -name 'custom_opp_*.run' 2>/dev/null | tr '\n' ' ')"
  else
    echo "no build.log yet"
  fi
  if [ -d $V/install ]; then
    echo "INSTALL: $(grep -o 'INSTALL_RC=[0-9-]*' $V/logs/install.log 2>/dev/null | tail -1)  set_env=$(ls $V/install/vendors/customize/bin/set_env.bash 2>/dev/null | wc -l)"
    echo "  opapi $(md5sum $V/install/vendors/customize/op_api/lib/libcust_opapi.so 2>/dev/null | cut -c1-12)"
    echo "  kernel .o: $(ls $V/install/vendors/customize/op_impl/ai_core/tbe/kernel/ascend910b/radius/*.o 2>/dev/null | wc -l) files"
  fi
done
echo
echo "=== lock/load ==="
cat /workspace/dsh/npu.lock/owner 2>/dev/null || echo "lock free"
uptime
