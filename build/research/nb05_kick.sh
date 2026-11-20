#!/bin/bash
set +e
echo "== gunzip nb02 =="
ls -l /workspace/dsh/scripts/nb02_measure.sh.gz
gunzip -f /workspace/dsh/scripts/nb02_measure.sh.gz
echo "gunzip rc=$?"
ls -l /workspace/dsh/scripts/nb02_measure.sh
head -3 /workspace/dsh/scripts/nb02_measure.sh
echo "== kick sweep =="
bash /workspace/dsh/scripts/nb02_measure.sh
sleep 8
ps -eo pid,etime,args | grep -E 'nb02_measure|driver2' | grep -v grep | head -3
echo "--- log tail ---"
tail -12 /workspace/dsh/reports/nb_sweep.log 2>/dev/null
