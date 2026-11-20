#!/bin/bash
set +e
echo "== date =="; date -u +%H:%M:%S
echo "== procs =="; ps -eo pid,etime,args | grep -E 'nb02_measure|driver2' | grep -v grep | head -4
echo "== tsv =="
cat /workspace/dsh/reports/nb_sweep.tsv 2>/dev/null
echo "== log tail =="
tail -25 /workspace/dsh/reports/nb_sweep.log 2>/dev/null
if [ -f /workspace/dsh/reports/nb_sweep.done ]; then echo "### SWEEP DONE ###"; fi
