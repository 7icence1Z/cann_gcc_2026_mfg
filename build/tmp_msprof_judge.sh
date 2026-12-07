#!/bin/bash
set +e
R=/workspace/run_9502
TAG=v2325
V=$R/inst/$TAG
I=$V/install/vendors/customize
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
MP=/usr/local/Ascend/cann-9.2.1/bin/msprof
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH

FIX=$R/reports/judge_fix
mkdir -p $FIX

echo "=== 1. Generate judge-scale fixtures ==="
gen() {
  local NAME=$1 MM=$2 KK=$3 NN=$4 DD=$5 RR=$6 DT=$7
  mkdir -p "$FIX/$NAME"
  if [ ! -f "$FIX/$NAME/x.bin" ]; then
    python3 -B $R/oracle_s.py $MM $KK $NN $DD $RR "$FIX/$NAME" $DT 1 1 0 batch 0 1.0
  fi
}
gen c1_j   75    32  1024  3  1.5   fp32
gen c3_j   2048  64  2048  2  0.50  fp16
gen c4_j   16384 64  16384 2  0.26  fp32
gen c5_j   5120  64  61440 3  0.52  fp16
gen c6_j   24576 31  6144  2  0.25  fp32

echo "=== 2. Run driver3 timing + verify on v2325 ==="
for spec in \
  "c1_j 75 32 1024 3 1.5 fp32" \
  "c3_j 2048 64 2048 2 0.50 fp16" \
  "c4_j 16384 64 16384 2 0.26 fp32" \
  "c5_j 5120 64 61440 3 0.52 fp16" \
  "c6_j 24576 31 6144 2 0.25 fp32"; do
  set -- $spec
  NAME=$1 MM=$2 KK=$3 NN=$4 DD=$5 RR=$6 DT=$7
  OUT=$($R/bin/driver3 $MM $KK $NN $DD $RR 10 "$FIX/$NAME" $DT 0 2>&1)
  echo "[$NAME] $(echo "$OUT" | grep -E '^RUN') | $(echo "$OUT" | grep -E '^TIMING')"
done

echo "=== 3. Run msprof PipeUtilization + Memory ==="
for metric in PipeUtilization Memory; do
  for spec in \
    "c4_j 16384 64 16384 2 0.26 fp32" \
    "c5_j 5120 64 61440 3 0.52 fp16" \
    "c6_j 24576 31 6144 2 0.25 fp32" \
    "c1_j 75 32 1024 3 1.5 fp32"; do
    set -- $spec
    NAME=$1 MM=$2 KK=$3 NN=$4 DD=$5 RR=$6 DT=$7
    OD=$R/reports/msprof_j/$TAG/${NAME}_${metric}
    rm -rf "$OD"; mkdir -p "$OD"
    $MP --output="$OD" --aic-metrics=$metric --ai-core=on \
      --application="$R/bin/driver3 $MM $KK $NN $DD $RR 3 $FIX/$NAME $DT 0" > "$OD/mp.log" 2>&1
    echo "MSPROF $NAME $metric rc=$?"
  done
done

echo "=== 4. Parse op_summary CSVs ==="
python3 -B - << 'PYEOF'
import glob, csv, os
base = '/workspace/run_9502/reports/msprof_j/v2325'
for cell in ['c4_j', 'c5_j', 'c6_j', 'c1_j']:
    print(f"\n--- {cell} ---")
    for metric in ['PipeUtilization', 'Memory']:
        csvs = sorted(glob.glob(f"{base}/{cell}_{metric}/**/op_summary*.csv", recursive=True))
        if not csvs:
            print(f"  [{metric}] NO op_summary.csv")
            continue
        with open(csvs[-1], newline='') as f:
            rows = list(csv.DictReader(f))
        rad = [r for r in rows if 'Radius' in (r.get('Op Name', '') + r.get('OP Type', ''))]
        if not rad:
            rad = rows
        r = rad[-1]
        keys = [k for k in r.keys() if any(x in k.lower() for x in [
            'op name', 'task type', 'block dim', 'task duration', 'aiv_', 'aic_',
            'vec', 'scalar', 'mte', 'ub_', 'l2', 'hbm', 'mac', 'pipe', 'bw'
        ])]
        print(f"  [{metric}] ({len(rad)} rows, showing last):")
        for k in keys:
            v = r[k]
            if v not in ('', 'N/A', '0', '0.0', '0.000'):
                print(f"    {k}: {v}")
PYEOF
