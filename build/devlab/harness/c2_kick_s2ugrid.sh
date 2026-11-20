#!/bin/bash
# detach the oracle grid (it runs ~2-3 min; the proxy 504s anything past ~60 s)
set +e
S=/workspace/dsh/c2
mkdir -p $S/logs
pkill -f c2_s2ugrid.sh 2>/dev/null
sleep 1
rm -f $S/s2ugrid.done
setsid nohup bash /workspace/dsh/scripts/c2_s2ugrid.sh > $S/logs/s2ugrid.out 2>&1 &
echo "kicked grid pid=$!"
sleep 6
echo "--- grid.out head ---"
head -12 $S/logs/s2ugrid.out
echo "--- s2u.tsv rows so far ---"
wc -l $S/s2u.tsv 2>/dev/null
