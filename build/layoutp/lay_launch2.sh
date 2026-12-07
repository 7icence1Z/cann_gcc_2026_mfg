cat > /workspace/dsh/scripts/lay_work.sh <<'WEOF'
#!/bin/bash
# 布局扰动族：串行构建 6 个变体（v511 基线 + 5 个扰动），装好并导出符号表
set +e
VROOT=/workspace/dsh/variants
S=/workspace/dsh/scripts
NAMES="v511-f2cast v556-lay-null v557-lay-swap v558-lay-nigrid v559-lay-movef2 v560-lay-shell"
for NAME in $NAMES; do
  V=$VROOT/$NAME
  echo "===== $NAME build start $(date +%H:%M:%S) ====="
  if [ ! -f $V/pkg.tar.gz ]; then echo "NO PKG for $NAME"; continue; fi
  md5sum $V/src/op_kernel/radius.cpp
  VAR_ROOT=$V bash $S/h61_build_real.sh > $V/logs/h61.log 2>&1
  echo "h61 rc=$?"
  n=0
  while [ ! -f $V/logs/build.done ]; do
    n=$((n+1))
    if [ $n -gt 300 ]; then echo "BUILD TIMEOUT"; break; fi
    sleep 5
  done
  echo "polls=$n"
  grep -E 'BUILD_RC=|error:' $V/logs/build.log | head -6
  ls -l $V/proj/build_out/custom_opp_*.run 2>/dev/null
  bash $S/h64_install.sh $V > $V/logs/h64.log 2>&1
  grep -E 'install rc=|MISSING' $V/logs/h64.log
  D=$V/install/vendors/customize/op_impl/ai_core/tbe/kernel/ascend910b/radius
  ls -l $D/*.o 2>/dev/null
  O=$(ls $D/*.o 2>/dev/null | head -1)
  if [ -n "$O" ]; then
    md5sum $O
    echo "--- symbols (size, addr) ---"
    nm -S -n $O 2>/dev/null | grep -E '_[01]$' | head -8
    echo "--- top5 by size ---"
    nm -S -n --size-sort $O 2>/dev/null | tail -5
  fi
  md5sum $V/install/vendors/customize/op_api/lib/libcust_opapi.so 2>/dev/null
  echo "===== $NAME done $(date +%H:%M:%S) ====="
done
echo ALLDONE
WEOF
setsid nohup bash /workspace/dsh/scripts/lay_work.sh > /workspace/dsh/scripts/lay_work.log 2>&1 < /dev/null &
sleep 2
echo LAUNCHED
ls -l /workspace/dsh/scripts/lay_work.log
