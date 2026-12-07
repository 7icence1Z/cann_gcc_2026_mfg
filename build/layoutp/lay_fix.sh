set +e
for p in $(pgrep -f lay_work.sh); do kill -9 $p; done
sleep 1
for p in $(pgrep -f 'variants/v5'); do
  c=$(tr '\0' ' ' < /proc/$p/cmdline 2>/dev/null)
  case "$c" in
    *lay_work*|*launch_build*) echo "kill $p $c"; kill -9 $p ;;
    *-lay*) echo "killcc $p"; kill -9 $p ;;
  esac
done
sleep 2
echo "--- survivors ---"
pgrep -af lay_work.sh
pgrep -af launch_build.sh
cat > /workspace/dsh/scripts/lay_work.sh <<'WEOF'
#!/bin/bash
# 布局扰动族：串行构建（v511 已装好；这里只建 6 个扰动）
set +e
VROOT=/workspace/dsh/variants
S=/workspace/dsh/scripts
NAMES="v561-lay-align64 v559-lay-movef2 v557-lay-swap v560-lay-shell v558-lay-nigrid v556-lay-null"
for NAME in $NAMES; do
  V=$VROOT/$NAME
  mkdir -p $V/logs
  echo "===== $NAME build start $(date +%H:%M:%S) ====="
  if [ ! -f $V/pkg.tar.gz ]; then echo "NO PKG for $NAME"; continue; fi
  rm -f $V/logs/build.done
  VAR_ROOT=$V bash $S/h61_build_real.sh > $V/logs/h61.log 2>&1
  echo "h61 rc=$?"
  n=0
  while [ ! -f $V/logs/build.done ]; do
    n=$((n+1))
    if [ $n -gt 400 ]; then echo "BUILD TIMEOUT"; break; fi
    sleep 5
  done
  echo "polls=$n"
  grep -E 'BUILD_RC=|error:' $V/logs/build.log | head -6
  bash $S/h64_install.sh $V > $V/logs/h64.log 2>&1
  grep -E 'install rc=|MISSING|no such' $V/logs/h64.log
  D=$V/install/vendors/customize/op_impl/ai_core/tbe/kernel/ascend910b/radius
  ls -l $D/*.o 2>/dev/null
  O=$(ls $D/*.o 2>/dev/null | head -1)
  if [ -n "$O" ]; then
    md5sum $O
    echo "--- entry symbols ---"
    nm -S -n $O 2>/dev/null | grep -E 'Radius_[0-9a-f]+_[01]_mix'
    echo "--- top4 by size ---"
    nm -S -n --size-sort $O 2>/dev/null | tail -4
  fi
  echo "===== $NAME done $(date +%H:%M:%S) ====="
done
echo ALLDONE
WEOF
setsid nohup bash /workspace/dsh/scripts/lay_work.sh > /workspace/dsh/scripts/lay_work.log 2>&1 < /dev/null &
sleep 2
echo RELAUNCHED
pgrep -af lay_work.sh
