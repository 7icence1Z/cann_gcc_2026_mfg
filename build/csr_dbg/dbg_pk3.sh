#!/bin/bash
set +e
R=/workspace/run_9502/reports/pkg
for T in v2136 v2325 v2325_b4; do
  echo "############ $T ############"
  for f in pkgtest c2 c4n16k c4n2k c5n64k c6 c1 c7 c8; do
    echo "---- $T/$f.log"
    grep -a "VARIANT\|RUN rc\|TIMING\|MSG:\|mismatch\|FAIL\|PASS" $R/$T/$f.log 2>/dev/null | head -6
  done
done
