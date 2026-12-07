#!/bin/bash
# us4_case.sh — 本机（HiDevLab 910B2）单点测量；所有产物只在 /workspace/us4/
#   kick:  bash us4_case.sh kick <var_dir> <m> <K> <n> <D> <r> <fp32|fp16> <tag>
#   env :  US4_BD (强制 blockDim)  US4_VAR (变体号)  US4_LC (launch-count)  US4_WU (warm-up)
set +e

if [ "$1" = "inner" ]; then
shift
V=$1; M=$2; KK=$3; NN=$4; DD=$5; RR=$6; DT=$7; TAG=$8
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
I=$V/install/vendors/customize
B=/workspace/us4/runs/$TAG
O=/workspace/us4/out/$TAG
LC=${US4_LC:-5}
WU=${US4_WU:-3}
mkdir -p $B $O
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
export VAR_NAME=$TAG
export VAR_MD5=$(md5sum $V/proj/op_kernel/radius.cpp | cut -c1-32)
echo "T_START=$(date -Is)"
echo "HOST=$(hostname)"
echo "MD5=$VAR_MD5 TAG=$TAG US4_BD=${US4_BD:-host} US4_VAR=${US4_VAR:-0} LC=$LC WU=$WU"
echo "SHAPE m=$M K=$KK n=$NN D=$DD r_req=$RR dt=$DT"

if [ ! -f $B/ref.bin ]; then
  /usr/local/python3.12.16/bin/python3 /workspace/dsh/bin/oracle3.py $M $KK $NN $DD $RR $B $DT
fi
R=$(cat $B/r.txt | tr -d '\n')
echo "R_used=$R"

rm -rf $O
mkdir -p $O
msprof op --output $O --aic-metrics PipeUtilization --launch-count $LC --warm-up $WU \
  /workspace/dsh/bin/driver2 $M $KK $NN $DD $R 3 $B $DT > $O/msprof.log 2>&1
echo "msprof_rc=$?"
tail -4 $O/msprof.log
CSV=$(ls $O/OPPROF_*/op_summary_*.csv 2>/dev/null | head -1)
echo "CSV=$CSV"
if [ -n "$CSV" ]; then
  /usr/local/python3.12.16/bin/python3 - "$CSV" <<'PY'
import csv, sys
p = sys.argv[1]
rows = list(csv.DictReader(open(p, encoding="utf-8", errors="replace")))
print("ROWS=%d" % len(rows))
keys = [k for k in (rows[0].keys() if rows else []) if ("Duration" in k or "Block Dim" in k or "Op Name" in k or "Task Type" in k)]
print("KEYS=" + " | ".join(x.strip() for x in keys))
for i, r in enumerate(rows):
    print("ROW %d :: " % i + " ; ".join("%s=%s" % (k.strip(), r[k]) for k in keys))
PY
fi
echo "T_END=$(date -Is)"
exit 0
fi

KIND=$1; shift
VAR=$1; M=$2; KK=$3; NN=$4; DD=$5; RR=$6; DT=$7; TAG=$8
LOG=/workspace/us4/logs/$TAG.log
mkdir -p /workspace/us4/logs
rm -f $LOG /workspace/us4/logs/$TAG.done
setsid nohup bash /workspace/us4/us4_case.sh inner \
  "$VAR" "$M" "$KK" "$NN" "$DD" "$RR" "$DT" "$TAG" > $LOG 2>&1 < /dev/null &
echo "KICKED tag=$TAG log=$LOG"
