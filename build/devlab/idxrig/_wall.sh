#!/bin/bash
D=/workspace/dsh/harness/idxrig
for R in 1 5 9; do
  S=$(date +%s%N)
  $D/driver $D/data 1 $R > /dev/null 2>&1
  E=$(date +%s%N)
  echo "REPS=$R wall_ms=$(( (E-S)/1000000 ))"
done
