#!/bin/bash
set +e
export VAR_ROOT=/workspace/dsh/variants/v378b-p6tail
V=$VAR_ROOT
rm -f $V/logs/build.done
mkdir -p $V/logs
echo "=== build v378b (lead's DB8A7764 / 105756 B) ==="
echo "pkg: $(stat -c%s $V/pkg.tar.gz 2>/dev/null) B"
md5sum $V/pkg.tar.gz 2>/dev/null
bash /workspace/dsh/scripts/h61_build_real.sh
echo "launched; waiting for build.done (max 480s)"
for i in $(seq 1 96); do
  if [ -f $V/logs/build.done ]; then echo "done after $((i*5))s"; break; fi
  sleep 5
done
echo "BUILD_RC=$(cat $V/logs/build.rc 2>/dev/null)"
tail -6 $V/logs/build.log 2>/dev/null
ls -l $V/logs/build.done 2>/dev/null || echo 'NOT DONE'
ls -l $V/proj/*.run 2>/dev/null
