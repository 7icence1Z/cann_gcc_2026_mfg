#!/bin/bash
set +e
R=/workspace/run_9502
echo "== pkg reports =="
ls -la $R/reports/pkg
echo "== pkg logs =="
for f in $R/reports/pkg/*/pkgtest.log; do echo "---- $f"; cat "$f"; done
echo "== inst trees =="
for t in v2325 v2325_b4; do
  echo "--- $t"
  find $R/inst/$t -maxdepth 6 -type f | head -60
done
echo "== build.sh =="
cat $R/build.sh
