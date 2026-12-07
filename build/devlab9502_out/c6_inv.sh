#!/bin/bash
cd /workspace/run_9502/logs/c6cells
for f in r1_*.log c1_*.log; do
  [ -f "$f" ] || continue
  r=$(grep -E '^RUN' $f | head -1)
  t=$(grep -E '^TIMING' $f | head -1)
  echo "$f|$(stat -c %y $f | cut -c12-19)|$r|$t"
done
