#!/bin/bash
R=/workspace/run_9502/reports/bench9
for U in c1 c2 c3 c4 c5 c6 c8; do
  if [ -d $R/$U ]; then
    echo -n "$U r="; cat $R/$U/r.txt 2>/dev/null | tr -d '\n'
    echo -n "  x.bin="; stat -c %s $R/$U/x.bin 2>/dev/null
    echo -n "  ref.bin="; stat -c %s $R/$U/ref.bin 2>/dev/null
  fi
done
