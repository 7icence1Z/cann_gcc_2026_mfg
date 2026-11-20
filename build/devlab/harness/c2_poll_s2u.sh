#!/bin/bash
# poll the grid; when done, show the raw shape of the rows plus a compact per-(tag,variant) table
set +e
S=/workspace/dsh/c2
if [ ! -f $S/s2ugrid.done ]; then
  echo "RUNNING  rows=$(wc -l < $S/s2u.tsv 2>/dev/null)  $(date +%H:%M:%S)"
  tail -1 $S/s2u.tsv 2>/dev/null
  tail -3 $S/logs/s2ugrid.out 2>/dev/null
  exit 0
fi
echo "DONE rows=$(wc -l < $S/s2u.tsv)"
echo "--- first 3 raw rows ---"
head -3 $S/s2u.tsv
echo "--- last row ---"
tail -1 $S/s2u.tsv
echo "--- fp16 probe ---"
grep FP16PROBE $S/logs/s2u.progress | tail -1
echo "--- keys seen in TIMING ---"
cut -f10 $S/s2u.tsv | tr ' ' '\n' | grep -E '=' | cut -d= -f1 | sort -u | tr '\n' ' '
echo
