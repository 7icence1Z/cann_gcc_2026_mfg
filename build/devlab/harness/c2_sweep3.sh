#!/bin/bash
# c2 — round-robin cost-structure sweep (3 passes, so slow drift hits every config equally).
#   Z family: r = 0        -> the kernel SKIPS the scan entirely (`if (r>0||r2>0)` L236)
#                             => pure floor: launch + routing + K empty writes
#   E family: r = 0.001    -> r2 > 0 so the scan RUNS but finds nothing
#                             => floor + count(n/bx) + head(n) + tail(n)  (three full loops)
#   F family: dense hits   -> window saturated so the tail pass never runs
#   usage: setsid nohup bash c2_sweep3.sh &  ; poll /workspace/dsh/c2/sweep3.done
set +e
V=${VAR_ROOT:-/workspace/dsh/variants/v373-ntab}
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
I=$V/install/vendors/customize
S=/workspace/dsh/c2
MD5=$(cut -d' ' -f1 $V/MD5.txt)
NAME=$(basename $V)
mkdir -p $S/sweep3 $S/logs && cd $S/sweep3
rm -f $S/sweep3.done
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I
PY=/usr/local/python3.12.16/bin/python3
OUT=$S/sweep3.tsv
PROG=$S/logs/sweep3.progress
CFGF=$S/configs3.txt
REPS=${REPS:-40}
NPASS=${NPASS:-3}

cat > $CFGF <<'CFGEOF'
# tag          D  m  K   n     bx by  th    rq    notes
R_n256        2  20 16  256   4  4   0     -1    r=0: scan SKIPPED, pure floor
R_n1k         2  20 16  1024  4  4   0     -1    r=0 floor
R_n2k         2  20 16  2048  4  4   0     -1    r=0 floor
R_n8k         2  20 16  8192  4  4   0     -1    r=0 floor
R_n2k_bx20    2  20 16  2048  20 20  0     -1    r=0 floor
R_m1          2  1  16  1024  4  4   0     -1    r=0 floor, m=1
R_K1          2  20 1   1024  4  4   0     -1    r=0 floor, K=1
R_K32         2  20 32  1024  4  4   0     -1    r=0 floor, K=32
D_bx20_n1k    2  20 16  1024  20 20  2560  0     dense F, bx=20, n=1024
D_bx20_n2k    2  20 16  2048  20 20  2560  0     dense F, bx=20, n=2048
D_bx8_n1k     2  20 16  1024  8  8   1024  0     dense F, bx=8,  n=1024
D_bx4_n512    2  20 16  512   4  4   512   0     dense F, bx=4,  n=512
D_bx4_n256    2  20 16  256   4  4   512   0     dense F, bx=4,  n=256
CFGEOF'
# tag    D  m  K   n     bx by  th    rq     notes
Z_n1k    2  20 16  1024  4  4   0     0      Z:r=0 floor, n=1024
Z_n2k    2  20 16  2048  4  4   0     0      Z:r=0 floor, n=2048
Z_m1     2  1  16  1024  4  4   0     0      Z:r=0 floor, m=1
E_n1k    2  20 16  1024  4  4   0     0.001  E:scan, 0 hits, n=1024
E_n2k    2  20 16  2048  4  4   0     0.001  E:scan, 0 hits, n=2048
E_n2k_bx20 2 20 16 2048 20 20  0     0.001  E:scan, 0 hits, n=2048, bx=20
E_n8k    2  20 16  8192  4  4   0     0.001  E:scan, 0 hits, n=8192
F_n256   2  20 16  256   4  4   512   0      F:winhits=128
F_n512   2  20 16  512   4  4   512   0      F
F_n1k    2  20 16  1024  4  4   512   0      F
F_n2k    2  20 16  2048  4  4   512   0      F
F_n4k    2  20 16  4096  4  4   512   0      F
F_n8k    2  20 16  8192  4  4   512   0      F
F_bx2    2  20 16  2048  2  2   256   0      F:winhits=128
F_bx8    2  20 16  2048  8  8   1024  0      F:winhits=128
F_bx16   2  20 16  2048  16 16  2048  0      F:winhits=128
F_bx20   2  20 16  2048  20 20  2560  0      F:winhits=128
F_b1y4   2  20 16  2048  1  4   128   0      c8 shape bx=1,by=4
F_K4     2  20 4   1024  4  4   128   0      F:winhits=32
F_K8     2  20 8   1024  4  4   256   0      F:winhits=64
F_K32    2  20 32  1024  4  4   1024  0      F:winhits=256
F_tiny   2  20 4   256   2  2   32    0      n=256 K=4 bx=2
CFGEOF

: > $OUT
echo -e "pass\ttag\tD\tm\tK\tn\tbx\tby\tr\trc\tverify\tfill_rate\tcsum\tmedian_us\tmin_us\tp10_us\tmean_us\tnotes" >> $OUT
echo "=== c2 sweep3 start $(date +%H:%M:%S) variant=$NAME md5=$MD5 reps=$REPS passes=$NPASS ===" >> $PROG

oracle_once() { # tag D m K n bx by rq th
  local tag=$1 D=$2 m=$3 K=$4 n=$5 bx=$6 by=$7 rq=$8 th=$9
  local B=$S/sweep3/${tag}
  mkdir -p $B
  $PY $S/oracle_c2.py $m $K $n $D $rq $bx $by $B fp32 $th > $B/oracle.log 2>&1
  tail -1 $B/oracle.log
}

run_one() { # pass tag D m K n bx by th notes
  local p=$1 tag=$2 D=$3 m=$4 K=$5 n=$6 bx=$7 by=$8 th=$9 notes=${10}
  local B=$S/sweep3/${tag}
  local r=$(cat $B/r.txt)
  local res=$(VAR_NAME=$NAME VAR_MD5=$MD5 LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64 \
        timeout 240 $S/driver3 $m $K $n $D $r $bx $by $REPS $B fp32 2>&1)
  local rc=$(echo "$res" | sed -n 's/.*RUN rc=\([0-9-]*\).*/\1/p')
  local ver=$(echo "$res" | sed -n 's/.*verify=\([A-Z]*\).*/\1/p')
  local med=$(echo "$res" | sed -n 's/.*median=\([0-9.]*\).*/\1/p')
  local mn=$(echo "$res" | sed -n 's/.*min=\([0-9.]*\).*/\1/p')
  local p10=$(echo "$res" | sed -n 's/.*p10=\([0-9.]*\).*/\1/p')
  local men=$(echo "$res" | sed -n 's/.*mean=\([0-9.]*\).*/\1/p')
  local fr=$(echo "$res" | sed -n 's/.*fill_rate=\([0-9.]*\).*/\1/p')
  local o=$(tail -1 $B/oracle.log)
  local cs=$(echo "$o" | sed -n 's/.*csum=\([0-9]*\).*/\1/p')
  echo -e "$p\t$tag\t$D\t$m\t$K\t$n\t$bx\t$by\t$r\t${rc:-NA}\t${ver:-NA}\t${fr:-NA}\t${cs:-NA}\t${med:-NA}\t${mn:-NA}\t${p10:-NA}\t${men:-NA}\t$notes" >> $OUT
  echo "p$p [$tag] n=$n bx=$bx K=$K m=$m r=$r -> rc=${rc:-NA} ${ver:-NA} med=${med:-NA} min=${mn:-NA} p10=${p10:-NA}" >> $PROG
}

echo "--- oracle pass $(date +%H:%M:%S) ---" >> $PROG
while read -r tag D m K n bx by th rq notes; do
  case "$tag" in ''|'#'*) continue;; esac
  o=$(oracle_once $tag $D $m $K $n $bx $by $rq $th)
  echo "[oracle $tag] $o" >> $PROG
done < $CFGF

for p in 1 2 3; do
  [ "$p" -gt "$NPASS" ] && break
  echo "--- pass $p $(date +%H:%M:%S) ---" >> $PROG
  while read -r tag D m K n bx by th rq notes; do
    case "$tag" in ''|'#'*) continue;; esac
    run_one $p $tag $D $m $K $n $bx $by $th "$notes"
  done < $CFGF
done
echo "=== c2 sweep3 done $(date +%H:%M:%S) ===" >> $PROG
touch $S/sweep3.done
