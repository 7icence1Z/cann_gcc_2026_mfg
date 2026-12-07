#!/bin/bash
# /workspace/entrytax/ms_sweep.sh <rung> <bd1,bd2,...> [reps]  -- msprof TaskDuration 扫描（判题机同源指标）
set +e
RUNG=$1; BDS=$2; REPS=${3:-12}
OUT=/workspace/entrytax/ms_r${RUNG}.csv
: > $OUT
echo "rung,bd,min_us,median_us,nop,blocknum,optype" >> $OUT
export RUNG
export BIN=/workspace/entrytax/bins/c1
PY=/usr/local/python3.12.16/bin/python3
for BD in $(echo $BDS | tr ',' ' '); do
  export BD
  bash /workspace/run_9502/msprof.sh et0 r${RUNG}b${BD} fp32 3 32 1024 75 0.1 0 $REPS > /dev/null 2>&1
  D=/workspace/run_9502/reports/msprof/et0/r${RUNG}b${BD}
  F=$(ls $D/PROF_*/mindstudio_profiler_output/op_summary_*.csv 2>/dev/null | head -1)
  if [ -z "$F" ]; then echo "$RUNG,$BD,NA,NA,0,-,-" >> $OUT; continue; fi
  $PY - "$F" "$RUNG" "$BD" >> $OUT <<'PYEOF'
import csv, sys
f, rung, bd = sys.argv[1], sys.argv[2], sys.argv[3]
rows = list(csv.DictReader(open(f)))
d = sorted(float(r["Task Duration(us)"]) for r in rows if r.get("Task Duration(us)"))
if not d:
    print("%s,%s,NA,NA,0,-,-" % (rung, bd)); raise SystemExit
bn = sorted(set((r.get("Block Num") or "?").strip() for r in rows))
ot = sorted(set((r.get("OP Type") or r.get("Op Type") or "-").strip() for r in rows))
print("%s,%s,%.3f,%.3f,%d,%s,%s" % (rung, bd, d[0], d[len(d)//2], len(d), "/".join(bn), "/".join(ot)))
PYEOF
done
echo "ALLDONE" >> $OUT
