#!/bin/bash
# c2 probe: what is on the box right now?
set +e
echo "== date =="; date
echo "== who is running (npu-smi) =="
npu-smi info 2>&1 | head -30
echo "== variants =="
ls -1 /workspace/dsh/variants 2>&1
echo "== v373 ready? =="
ls -l /workspace/dsh/variants/v373-ntab/MD5.txt /workspace/dsh/variants/v373-ntab/run/driver /workspace/dsh/variants/v373-ntab/logs/*.done 2>&1
echo "== shared bin =="
ls -l /workspace/dsh/bin 2>&1
echo "== v373 sweep/run logs =="
ls -l /workspace/dsh/variants/v373-ntab/logs 2>&1 | head -20
echo "== any sweep.tsv =="
for f in /workspace/dsh/variants/*/logs/sweep.tsv; do echo "--- $f"; cat "$f" 2>/dev/null | head -40; done
echo "== process list =="
ps -eo pid,etime,cmd 2>&1 | grep -Ev 'ps -eo|grep -E' | tail -15
