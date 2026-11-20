#!/bin/bash
# h9j — 实验 L：三臂裁决「镜像成本挂在谁身上」
#   A=v373 原样   B=+N条标量链注入执行符号内部(永不执行)   C=同样代码放独立 noinline 符号
#   shape = 真 c1 形状 (m=75 K=32 n=256 D=3 fp32)，本机 22.300 vs 官方 22.340（-0.2%）
#   同锁背靠背交替，每臂 10 轮 × reps=30，报 10 个 min 的中位数 + 全部 10 个值
set +e
S=/workspace/dsh/bin
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
REP=/workspace/dsh/reports
source /workspace/dsh/bin/npu.sh
echo "=== h9j wait for build $(date -u +%H:%M:%S) ==="
for i in $(seq 1 60); do
  [ -f $REP/mirror_build.done ] && break
  sleep 10
done
[ -f $REP/mirror_build.done ] || { echo "BUILD TIMEOUT/FAIL — abort"; exit 3; }
echo "build done at $(date -u +%H:%M:%S)"

: > $REP/l_mirror.tsv
exec >> $REP/l_mirror.log 2>&1
M=75; KK=32; NN=256; DD=3; DT=fp32; FL=1.0
B=$S/bins/L_c1
mkdir -p $B
[ -s $B/ref.bin ] || /usr/local/python3.12.16/bin/python3 $S/oracle4.py $M $KK $NN $DD 0.0 $B $DT $FL > $B/o.log 2>&1
R=$(cat $B/r.txt)
echo "r=$R  shape m=$M K=$KK n=$NN D=$DD $DT fill=$FL"

run() {
  local arm=$1 V
  case $arm in
    A) V=/workspace/dsh/variants/v373-ntab ;;
    B) V=/workspace/dsh/variants/mirrorB ;;
    C) V=/workspace/dsh/variants/mirrorC ;;
  esac
  local I=$V/install/vendors/customize
  local MD5=$(cut -d' ' -f1 $V/MD5.txt)
  VAR_NAME=$arm VAR_MD5=$MD5 ASCEND_CUSTOM_OPP_PATH=$I \
  LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64 \
  timeout 900 $S/driver2 $M $KK $NN $DD $R 30 $B $DT 2>&1
}

npu_acquire Lmirror < /dev/null
npu_fp
echo
echo 'round arm min med verify mm'
for r in 1 2 3 4 5 6 7 8 9 10; do
  for arm in A B C; do
    o=$(run $arm)
    mn=$(echo "$o"|sed -n 's/.*min=\([0-9.]*\).*/\1/p')
    md=$(echo "$o"|sed -n 's/.*median=\([0-9.]*\).*/\1/p')
    vf=$(echo "$o"|sed -n 's/.*verify=\([A-Z]*\).*/\1/p')
    mm=$(echo "$o"|sed -n 's/.*mismatches=\([0-9-]*\).*/\1/p')
    echo "$r $arm $mn $md $vf $mm"
    echo -e "$r\t$arm\t$mn\t$md\t$vf\t$mm" >> $REP/l_mirror.tsv
  done
  npu_fp
done
npu_release

echo
echo '=== 汇总（每臂 10 个 min）==='
for arm in A B C; do
  vals=$(awk -v a=$arm 'NR>0 && $2==a {print $3}' $REP/l_mirror.tsv | sort -n | tr '\n' ' ')
  med=$(awk -v a=$arm 'NR>0 && $2==a {print $3}' $REP/l_mirror.tsv | sort -n | awk '{v[NR]=$1} END{n=NR; if(n%2)printf "%.3f", v[(n+1)/2]; else printf "%.3f", (v[n/2]+v[n/2+1])/2}')
  best=$(awk -v a=$arm 'NR>0 && $2==a {print $3}' $REP/l_mirror.tsv | sort -n | head -1)
  echo "$arm  mins: $vals"
  echo "$arm  median-of-mins=$med  best=$best"
done
echo
echo '=== 判据（预登记，不许事后改）==='
echo 'B 慢、C 不慢  => 执行区域取指 => 冷路径切分是主攻'
echo 'B 和 C 一样慢 => 总镜像/装载 => 必须真删代码'
echo 'B、C 都不慢   => 镜像论死掉'
echo "=== h9j done $(date -u +%H:%M:%S) ==="
touch $REP/l_mirror.done
