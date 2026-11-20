#!/bin/bash
# c2 — 5-way round-robin A/B on the c2 (fp32, D=2, seg) path.
#   v373-ntab  : current baseline (the package behind shot 161)
#   wvu        : v373 + 4-point unrolled v313 loops          (single var vs v373)
#   wvoff      : v367-wrapfloor with the multi-batch vector arm disabled (control)
#   wv1        : v367-wrapfloor as shipped, WV_MIN=1, WV_NB=1024
#   wv64       : same but WV_NB=64                           (single var vs wv1)
#   usage: setsid nohup bash c2_ab.sh &  ; poll $S/ab.done
set +e
S=/workspace/dsh/c2
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
BASE=/workspace/dsh/variants
PY=/usr/local/python3.12.16/bin/python3
OUT=$S/ab.tsv
PROG=$S/logs/ab.progress
REPS=${REPS:-40}
NPASS=${NPASS:-3}
VARIANTS="v373-ntab wvu wvoff wv1 wv64"
mkdir -p $S/absweep $S/logs && cd $S/absweep
rm -f $S/ab.done
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $BASE/v373-ntab/install/vendors/customize/bin/set_env.bash 2>/dev/null

cat > $S/abcfg.txt <<'CFGEOF'
# tag    n     bx  by  K   th    rq     notes
A128     128   4   4   16  256   0      dense F winhits=64
A192     192   4   4   16  256   0      dense F
A256     256   4   4   16  256   0      dense F
A384     384   4   4   16  256   0      dense F
A512     512   4   4   16  256   0      dense F
A1k      1024  4   4   16  256   0      dense F
A2k      2048  4   4   16  256   0      dense F
B1k20    1024  20  20  16  1280  0      dense F bx=20
B2k20    2048  20  20  16  1280  0      dense F bx=20
Z192     192   4   4   16  0     -1     r=0: scan skipped (floor)
Z512     512   4   4   16  0     -1     r=0 floor
E512     512   4   4   16  0     0.001  scan runs, 0 hits
E1k      1024  4   4   16  0     0.001  scan runs, 0 hits
E2k      2048  4   4   16  0     0.001  scan runs, 0 hits
U2k0     2048  1   4   64  0     -1     probe=FALSE (K=64) -> unrolled path, r=0 floor
U2kE     2048  1   4   64  0     0.001  probe=FALSE -> unrolled path, 0 hits, 2048 lanes
CFGEOF

: > $OUT
echo -e "pass\tvariant\tMD5\ttag\tn\tbx\tK\tr\trc\tverify\tfill_rate\tcsum\tmedian_us\tmin_us\tp10_us\tmean_us\tlib\tnotes" >> $OUT
echo "=== c2 ab start $(date +%H:%M:%S) reps=$REPS passes=$NPASS ===" >> $PROG

for V in $VARIANTS; do
  I=$BASE/$V/install/vendors/customize
  echo "variant $V md5=$(cut -d' ' -f1 $BASE/$V/MD5.txt) lib=$(ls -l $I/op_api/lib/libcust_opapi.so 2>/dev/null | awk '{print $5}')" >> $PROG
done

# ---- oracle once per config (variant independent) ----
while read -r tag n bx by K th rq notes; do
  case "$tag" in ''|'#'*) continue;; esac
  B=$S/absweep/$tag; mkdir -p $B
  $PY $S/oracle_c2.py 20 $K $n 2 $rq $bx $by $B fp32 $th > $B/oracle.log 2>&1
  echo "[oracle $tag] $(tail -1 $B/oracle.log)" >> $PROG
done < $S/abcfg.txt

run_one() { # pass variant tag n bx by K th notes
  local p=$1 V=$2 tag=$3 n=$4 bx=$5 by=$6 K=$7
  local I=$BASE/$V/install/vendors/customize
  local B=$S/absweep/$tag
  local r=$(cat $B/r.txt)
  local md5=$(cut -d' ' -f1 $BASE/$V/MD5.txt)
  local res=$(LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64 ASCEND_CUSTOM_OPP_PATH=$I \
        VAR_NAME=$V VAR_MD5=$md5 \
        timeout 240 $S/driver3 20 $K $n 2 $r $bx $by $REPS $B fp32 2>&1)
  local rc=$(echo "$res" | sed -n 's/.*RUN rc=\([0-9-]*\).*/\1/p')
  local ver=$(echo "$res" | sed -n 's/.*verify=\([A-Z]*\).*/\1/p')
  local med=$(echo "$res" | sed -n 's/.*median=\([0-9.]*\).*/\1/p')
  local mn=$(echo "$res" | sed -n 's/.*min=\([0-9.]*\).*/\1/p')
  local p10=$(echo "$res" | sed -n 's/.*p10=\([0-9.]*\).*/\1/p')
  local men=$(echo "$res" | sed -n 's/.*mean=\([0-9.]*\).*/\1/p')
  local fr=$(echo "$res" | sed -n 's/.*fill_rate=\([0-9.]*\).*/\1/p')
  local lib=$(echo "$res" | sed -n 's/^LIB aclnnRadius from \(.*\)$/\1/p' | xargs -r basename)
  local o=$(tail -1 $B/oracle.log)
  local cs=$(echo "$o" | sed -n 's/.*csum=\([0-9]*\).*/\1/p')
  local notes=$(grep -E "^$tag[[:space:]]" $S/abcfg.txt | awk '{print $NF}')
  echo -e "$p\t$V\t$md5\t$tag\t$n\t$bx/$by\t$K\t$r\t${rc:-NA}\t${ver:-NA}\t${fr:-NA}\t${cs:-NA}\t${med:-NA}\t${mn:-NA}\t${p10:-NA}\t${men:-NA}\t${lib:-NA}\t$notes" >> $OUT
  echo "p$p $V [$tag] n=$n bx=$bx -> rc=${rc:-NA} ${ver:-NA} med=${med:-NA} min=${mn:-NA} p10=${p10:-NA} lib=${lib:-NA}" >> $PROG
}

for p in 1 2 3; do
  [ "$p" -gt "$NPASS" ] && break
  echo "--- pass $p $(date +%H:%M:%S) ---" >> $PROG
  while read -r tag n bx by K th rq notes; do
    case "$tag" in ''|'#'*) continue;; esac
    for V in $VARIANTS; do
      run_one $p $V $tag $n $bx $by $K "$th" "$notes"
    done
  done < $S/abcfg.txt
done
echo "=== c2 ab done $(date +%H:%M:%S) ===" >> $PROG
touch $S/ab.done
