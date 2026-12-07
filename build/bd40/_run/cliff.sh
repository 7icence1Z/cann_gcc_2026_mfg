#!/bin/bash
# cliff.sh —— 核数悬崖扫描：只改 SetBlockDim 的那个整数，量 ms 级夹具的 kernel 时间。
#
#   usage: cliff.sh <priv-name> <fixture> <rounds> <reps> <B,B,B,...>
#     例：cliff.sh bdenv fx_c4like 3 20 24,32,36,38,39,40,41,42,44,48
#
# 为什么这是"最干净的一把尺子"：
#   设物理可用 AIV = N、申请块数 = B。每个块干 W/B 的活；
#     B <= N ⇒ 一波跑完，时间 ≈ W/B（随 B 单调降，斜率平缓）
#     B  = N+1 ⇒ ceil(B/N) = 2 波 ⇒ 时间跳 (2/(N+1))/(1/N) = 2N/(N+1) ≈ 1.95×
#   ⇒ 那个 ~2× 的悬崖落在 N+1 上。ms 级格读数稳定性 ±0.3%，读悬崖绰绰有余。
#   （blockIdx 覆盖实验读不出这件事：B > N 时 B 个块会分两波全部跑完 ⇒ 覆盖=B、语义对、时间是两波。）
#
# 依赖：pk_bdenv 已安装（host 认 RADIUS_BD 环境变量），$R/driver3 已编译。
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
R=/workspace/dsh/wr/ab
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
pn=$1; fx=$2; ROUNDS=${3:-3}; REPS=${4:-20}; BLIST=$5
I2=$R/pinstall/$pn/vendors/custom
MD5=$(cat $R/pinstall/$pn/kernel_md5.txt 2>/dev/null)
echo "== cliff  priv=$pn  fixture=$fx  rounds=$ROUNDS  reps=$REPS  kernel_md5=$MD5"
echo "== meta: $(cat $R/fx_$fx/meta.txt 2>/dev/null)"
echo "== driver3: $(test -x $R/driver3 && echo present || echo MISSING)"
export LD_LIBRARY_PATH=$I2/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
export ASCEND_CUSTOM_OPP_PATH=$I2
D=$R/cliff_${fx}_${pn}
mkdir -p $D
rm -f $D/*.log $D/rows.tsv
: > $D/rows.tsv

IFS=',' read -ra BS <<< "$BLIST"
for r in $(seq 1 $ROUNDS); do
  # 交替方向：奇数轮升序、偶数轮降序（把任何单调漂移与 B 解耦）
  if [ $((r % 2)) -eq 1 ]; then
    ORDER=("${BS[@]}")
  else
    ORDER=(); for ((i=${#BS[@]}-1;i>=0;i--)); do ORDER+=("${BS[$i]}"); done
  fi
  for B in "${ORDER[@]}"; do
    LOG=$D/r${r}_b${B}.log
    RADIUS_BD=$B timeout 900 $R/driver3 $R/fx_$fx $REPS > $LOG 2>&1
    rc=$?
    tm=$(grep -m1 '^TIMING ' $LOG)
    run=$(grep -m1 '^RUN ' $LOG | sed 's/ mismatches=.*//')
    mn=$(echo "$tm" | sed 's/.* min=\([0-9.]*\).*/\1/')
    md=$(echo "$tm" | sed 's/.* median=\([0-9.]*\).*/\1/')
    echo "r=$r B=$B rc=$rc | $run | $tm"
    grep -m1 '^\[BDENV\]' $LOG
    echo -e "r\tB\tmin_us\tmed_us" >> $D/rows.tsv
    echo -e "$r\t$B\t$mn\t$md" >> $D/rows.tsv
  done
done

echo
echo "== 汇总（每档跨轮：min 取最小、median 取最小、并给轮间极差）=="
awk -F'\t' 'NR%2==0 {b[$2]++; if(mn[$2]==""||$3<mn[$2])mn[$2]=$3; if($3>mx[$2])mx[$2]=$3; if(md[$2]==""||$4<md[$2])md[$2]=$4; k[$2]=1}
END {
  printf "%-4s %10s %10s %10s %10s %8s\n","B","min_us","median_us","min_hi","spread","rc";
  n=0; split("",kk);
  for (i in k) { n++; ord[n]=i+0 }
  # 插入排序
  for (i=2;i<=n;i++){ v=ord[i]; j=i-1; while(j>0 && ord[j]>v){ord[j+1]=ord[j]; j--} ord[j+1]=v }
  for (i=1;i<=n;i++){ B=ord[i];
    sp = (mn[B]>0)? (mx[B]/mn[B]-1)*100 : 0;
    printf "%-4d %10.3f %10.3f %10.3f %7.2f%% %8d\n", B, mn[B], md[B], mx[B], sp, b[B];
  }
}' $D/rows.tsv

echo
echo "== 相邻比值（按 min_us；>1.5 即悬崖）=="
awk -F'\t' 'NR%2==0 { if(mn[$2]==""||$3<mn[$2])mn[$2]=$3; k[$2]=1 }
END { n=0; for (i in k){n++; ord[n]=i+0}
  for (i=2;i<=n;i++){ v=ord[i]; j=i-1; while(j>0 && ord[j]>v){ord[j+1]=ord[j]; j--} ord[j+1]=v }
  for (i=1;i<n;i++){ a=ord[i]; c=ord[i+1];
    printf "  %d -> %d : %.3f  (一波期望 %.3f；两波期望 %.3f)\n", a, c, mn[c]/mn[a], a/(a+1.0), 2.0*a/(a+1.0) }
}' $D/rows.tsv
