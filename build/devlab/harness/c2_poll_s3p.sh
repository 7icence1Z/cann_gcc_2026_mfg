#!/bin/bash
# poll the grid; when done, show the raw shape of the rows plus a compact per-(tag,variant) table
set +e
S=/workspace/dsh/c2
if [ ! -f $S/s3pgrid.done ]; then
  echo "RUNNING  rows=$(wc -l < $S/s3p.tsv 2>/dev/null)  $(date +%H:%M:%S)"
  tail -1 $S/s3p.tsv 2>/dev/null
  tail -3 $S/logs/s3pgrid.out 2>/dev/null
  exit 0
fi
echo "DONE rows=$(wc -l < $S/s3p.tsv)"
echo "--- first 3 raw rows ---"
head -3 $S/s3p.tsv
echo "--- last row ---"
tail -1 $S/s3p.tsv
echo "--- fp16 probe ---"
grep FP16PROBE $S/logs/s3p.progress | tail -1
echo "--- keys seen in TIMING ---"
cut -f10 $S/s3p.tsv | tr ' ' '\n' | grep -E '=' | cut -d= -f1 | sort -u | tr '\n' ' '
echo
