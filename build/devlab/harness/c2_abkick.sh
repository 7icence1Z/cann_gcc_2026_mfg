#!/bin/bash
# c2 — launch the 5-way A/B once all variants are installed
set +e
S=/workspace/dsh/c2
echo "== date =="; date
echo "== stage =="; cat $S/logs/stage.progress 2>&1
for V in v373-ntab wvu wvoff wv1 wv64; do
  printf '%-10s %s\n' $V "$(ls -l /workspace/dsh/variants/$V/install/vendors/customize/op_api/lib/libcust_opapi.so 2>&1 | awk '{print $5}')"
done
echo "== r.txt sample =="
ls /workspace/dsh/c2/absweep 2>/dev/null | head -3
cat /workspace/dsh/c2/absweep/*/r.txt 2>/dev/null | head -3
echo "== driver3 =="; ls -l $S/driver3 2>&1 | tail -1
echo "== oracle c2 =="; ls -l $S/oracle_c2.py 2>&1 | tail -1

if [ ! -f $S/stage_all.done ]; then echo "STAGE NOT DONE"; exit 0; fi
if [ ! -f /workspace/dsh/variants/wv64/install/vendors/customize/op_api/lib/libcust_opapi.so ]; then echo "wv64 NOT INSTALLED"; exit 0; fi
if [ -f $S/ab.done ]; then echo "AB ALREADY DONE"; exit 0; fi
if pgrep -f c2_ab.sh > /dev/null; then echo "AB ALREADY RUNNING"; exit 0; fi

rm -f $S/ab.done
setsid nohup bash /workspace/dsh/scripts/c2_ab.sh > $S/logs/nohup_ab.log 2>&1 < /dev/null &
echo "AB LAUNCHED pid=$!"
sleep 45
echo "--- ab progress ---"; tail -12 $S/logs/ab.progress 2>&1
echo "--- ab tsv ---"; cat $S/ab.tsv 2>/dev/null | head -8
