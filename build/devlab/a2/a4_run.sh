#!/bin/bash
# Interleaved A/B: v431-pairnb vs v439-tightscan, both arms, same session.
# Compares variants INSIDE a round so drift/thermals cannot masquerade as a variant effect.
#   bash a4_run.sh [reps] [rounds]
set +e
D=/workspace/dsh/a2
cd $D || exit 2
REPS=${1:-40}
ROUNDS=${2:-4}
M=520; KK=32; N=16385; DD=2; R=0.5
for A in A B; do
  if [ ! -f fx$A/ref.bin ]; then python3 $D/gen_a2.py $D/fx$A $M $KK $N $DD $A || exit 3; fi
done
LOGF=$D/a4.log
: >> $LOGF
for V in v431-pairnb v439-tightscan; do
  I=/workspace/dsh/variants/$V/install
  if [ ! -d "$I" ]; then echo "NOVAR $V" | tee -a $LOGF; exit 4; fi
done
for round in $(seq 1 $ROUNDS); do
  for V in v431-pairnb v439-tightscan; do
    I=/workspace/dsh/variants/$V/install
    MD=$(cut -d' ' -f1 /workspace/dsh/variants/$V/MD5.txt)
    source /usr/local/Ascend/ascend-toolkit/set_env.sh >/dev/null 2>&1
    source $I/vendors/customize/bin/set_env.bash >/dev/null 2>&1
    for A in A B; do
      OUT=$(VAR_NAME=$V VAR_MD5=$MD \
        LD_LIBRARY_PATH=$I/op_api/lib:/usr/local/Ascend/cann-9.2.1/aarch64-linux/lib64:$LD_LIBRARY_PATH \
        timeout 300 ./driver2w $M $KK $N $DD $R $REPS fx$A fp32 2>&1)
      W=$(echo "$OUT" | grep -o 'per_rep_us=[0-9.]*' | cut -d= -f2)
      P=$(echo "$OUT" | grep -o 'verify=[A-Z]*' | cut -d= -f2)
      echo "R$round $V arm=$A per_rep_us=$W verify=$P" | tee -a $LOGF
    done
  done
done
echo
echo "===== medians per (variant, arm) ====="
for V in v431-pairnb v439-tightscan; do
  for A in A B; do
    grep " $V arm=$A " $LOGF | grep -o 'per_rep_us=[0-9.]*' | cut -d= -f2 | sort -n | \
      awk -v v=$V -v a=$A '{x[NR]=$1} END{if(NR>0){m=(NR%2)?x[(NR+1)/2]:(x[NR/2]+x[NR/2+1])/2; printf "  %-16s arm=%s n=%d med=%.2f min=%.2f max=%.2f\n", v, a, NR, m, x[1], x[NR]}}'
  done
done
