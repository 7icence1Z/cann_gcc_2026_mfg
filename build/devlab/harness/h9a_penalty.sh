#!/bin/bash
# h9a — 体积税专格（lead 的 blocking 一格）
#   fp32 D=3 m=75 K=32 n=1024 dense(fill=1.0)
#   全槽满 ⇒ p6need=0 ⇒ `p6need>=512` 门控关 ⇒ 两臂执行路径逐条相同，只剩代码体积差
#   同一把锁内 A/B 交替 10 轮，每轮 30 reps，取 min；报 10 个 min 的全部值与中位数
set +e
S=/workspace/dsh/bin
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
REP=/workspace/dsh/reports
source /workspace/dsh/bin/npu.sh
OUT=$REP/penalty.tsv
LOG=$REP/penalty.log
: > $LOG
exec >> $LOG 2>&1
echo "=== h9a penalty start $(date -u +%H:%M:%S) ==="

echo '--- 0. 设备占用普查（必须为空）---'
ps -eo pid,etime,args | grep -E 'c2_ab|c2_waitagg|driver[0-9]?|driver2' | grep -v grep | head -6
echo '--- end census ---'

echo '--- 0b. kernel .o 指纹（防串味）---'
md5sum /workspace/dsh/variants/v373-ntab/install/vendors/customize/op_impl/ai_core/tbe/kernel/ascend910b/radius/*.o | cut -c1-8 | tr '\n' ' '; echo ' <- v373'
md5sum /workspace/dsh/variants/v378b-p6tail/install/vendors/customize/op_impl/ai_core/tbe/kernel/ascend910b/radius/*.o | cut -c1-8 | tr '\n' ' '; echo ' <- v378b'

npu_acquire pen-v378 < /dev/null
npu_fp

M=75; KK=32; NN=1024; DD=3; DT=fp32; FL=1.0; REPS=30
B=$S/bins/pen_${DT}_${DD}_${M}_${KK}_${NN}
mkdir -p $B
if [ ! -s $B/ref.bin ]; then
  /usr/local/python3.12.16/bin/python3 $S/oracle4.py $M $KK $NN $DD 0.0 $B $DT $FL
fi
R=$(cat $B/r.txt)
echo "oracle: $(tail -1 $B/oracle4.log 2>/dev/null || echo 'see above')  R=$R"
[ -z "$R" ] && { echo 'NO ORACLE -> abort'; npu_release; exit 1; }

printf 'round\tarm\tmin\tmedian\tverify\tmismatches\n' > $OUT
declare -A A B_
for r in 1 2 3 4 5 6 7 8 9 10; do
  for arm in v373 v378b; do
    if [ "$arm" = "v373" ]; then V=/workspace/dsh/variants/v373-ntab; else V=/workspace/dsh/variants/v378b-p6tail; fi
    I=$V/install/vendors/customize
    MD5=$(cut -d' ' -f1 $V/MD5.txt)
    npu_fp
    res=$(VAR_NAME=$arm VAR_MD5=$MD5 ASCEND_CUSTOM_OPP_PATH=$I \
          LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64 \
          timeout 600 $S/driver2 $M $KK $NN $DD $R $REPS $B $DT 2>&1)
    mn=$(echo "$res" | sed -n 's/.*min=\([0-9.]*\).*/\1/p')
    me=$(echo "$res" | sed -n 's/.*median=\([0-9.]*\).*/\1/p')
    ver=$(echo "$res" | sed -n 's/.*verify=\([A-Z]*\).*/\1/p')
    mm=$(echo "$res" | sed -n 's/.*mismatches=\([0-9-]*\).*/\1/p')
    printf "%s\t%s\t%s\t%s\t%s\t%s\n" "$r" "$arm" "${mn:-NA}" "${me:-NA}" "${ver:-NA}" "${mm:-NA}" >> $OUT
    echo "r=$r $arm min=${mn:-NA} med=${me:-NA} $ver mm=${mm:-NA}"
    if [ "$arm" = "v373" ]; then A[$r]=$mn; else B_[$r]=$mn; fi
  done
done

echo
echo '=== 汇总（10 轮交替，取每轮 min）==='
printf '%s\n' "${A[@]}" | sort -n | tr '\n' ' '; echo ' <- v373 mins'
printf '%s\n' "${B_[@]}" | sort -n | tr '\n' ' '; echo ' <- v378b mins'
ma=$(printf '%s\n' "${A[@]}" | sort -n | awk '{v[NR]=$1} END{print (NR%2)?v[(NR+1)/2]:(v[NR/2]+v[NR/2+1])/2}')
mb=$(printf '%s\n' "${B_[@]}" | sort -n | awk '{v[NR]=$1} END{print (NR%2)?v[(NR+1)/2]:(v[NR/2]+v[NR/2+1])/2}')
mina=$(printf '%s\n' "${A[@]}" | sort -n | head -1)
minb=$(printf '%s\n' "${B_[@]}" | sort -n | head -1)
echo "median-of-mins : v373=$ma  v378b=$mb  ratio=$(awk "BEGIN{printf \"%.3f\", $mb/$ma}")"
echo "best min       : v373=$mina v378b=$minb ratio=$(awk "BEGIN{printf \"%.3f\", $minb/$mina}")"
echo "PENALTY_us     : $(awk "BEGIN{printf \"%+.2f\", $mb-$ma}") (median-of-mins)   $(awk "BEGIN{printf \"%+.2f\", $minb-$mina}") (best)"
echo "bytes          : 105756 vs 103771 = +1985 B (op_kernel/radius.cpp)"
npu_release
echo "=== h9a done $(date -u +%H:%M:%S) ==="
