#!/bin/bash
# h9l — 一根链条：① 重建体积砝码臂 B/C ② 自检符号字节 ③ §P 反解 c1 形状 ④ 实验 L 三臂裁决
#   B: 砝码注入 RadiusGridScan 模板体 => 随 4 个实例化各复制一份，落进执行符号
#   C: 砝码 = 1 份独立 __aicore__ noinline 符号 => 总镜像 +，执行符号不变
#   N_B*4 ≈ N_C => 两臂总字节相当
set +e
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
S=/workspace/dsh/bin
REP=/workspace/dsh/reports
PY=/usr/local/python3.12.16/bin/python3
NB=${NB:-450}
NC=${NC:-1800}
source /workspace/dsh/bin/npu.sh
: > $REP/l_chain.log
exec >> $REP/l_chain.log 2>&1
echo "=== h9l chain start $(date -u +%H:%M:%S)  NB=$NB NC=$NC ==="

mkjson() {
cat > $1/radius.json <<'EOF'
[
{ "op": "Radius",
  "input_desc": [
    {"name": "x", "param_type": "required", "format": ["ND"], "type": ["float"]},
    {"name": "y", "param_type": "required", "format": ["ND"], "type": ["float"]},
    {"name": "ptr_x", "param_type": "required", "format": ["ND"], "type": ["int64"]},
    {"name": "ptr_y", "param_type": "required", "format": ["ND"], "type": ["int64"]} ],
  "output_desc": [
    {"name": "out", "param_type": "required", "format": ["ND"], "type": ["int64"]} ] }
]
EOF
}

build_arm() {   # $1 = mirrorB|mirrorC  $2 = N
  local arm=$1 n=$2 A V
  A=${arm#mirror}; V=/workspace/dsh/variants/$arm
  echo; echo "################## build $arm (N=$n) ##################"
  rm -rf $V; mkdir -p $V/logs
  cp -r /workspace/dsh/variants/v373-ntab/src $V/src
  $PY /workspace/dsh/scripts/h9g_mkballast.py $V/src/op_kernel/radius.cpp $V/src/op_kernel/r.tmp $A $n || return 1
  mv $V/src/op_kernel/r.tmp $V/src/op_kernel/radius.cpp
  md5sum $V/src/op_kernel/radius.cpp | tee $V/MD5.txt
  mkjson $V
  msopgen gen -i $V/radius.json -c ai_core-ascend910b3 -f aclnn -lan cpp -out $V/proj -op Radius > $V/logs/gen.log 2>&1
  echo "gen rc=$?"
  cp -f $V/src/op_kernel/radius.cpp          $V/proj/op_kernel/radius.cpp
  cp -f $V/src/op_kernel/radius_tiling.h     $V/proj/op_kernel/radius_tiling.h
  cp -f $V/src/op_kernel/tiling_key_radius.h $V/proj/op_kernel/tiling_key_radius.h
  cp -f $V/src/op_host/radius.cpp            $V/proj/op_host/radius.cpp
  ( cd $V/proj && source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null && timeout 900 bash build.sh > $V/logs/build.log 2>&1 )
  echo "BUILD_RC=$?"
  grep -c . $V/logs/build.log > /dev/null
  grep -iE '^.*error:' $V/logs/build.log | head -3
  bash /workspace/dsh/scripts/h64_install.sh $V 2>&1 | tail -6
}

entrysize() {   # 执行符号字节
  local d=/workspace/dsh/variants/$1/install/vendors/customize/op_impl/ai_core/tbe/kernel/ascend910b/radius
  local o=$(ls $d/Radius_22c53a4a*.o 2>/dev/null | head -1)
  [ -z "$o" ] && { echo 0; return; }
  nm --size-sort -S -n "$o" 2>/dev/null | awk '{print strtonum("0x"$2)}' | sort -rn | head -1
}

build_arm mirrorB $NB
build_arm mirrorC $NC

echo
echo "=== 符号字节自检 ==="
for a in v373-ntab mirrorB mirrorC; do
  ES=$(entrysize $a)
  FO=$(ls /workspace/dsh/variants/$a/install/vendors/customize/op_impl/ai_core/tbe/kernel/ascend910b/radius/*.o 2>/dev/null | head -1)
  echo "$a  entry_symbol=$ES  file=$( [ -n "$FO" ] && stat -c%s $FO || echo 0)"
done

# ---------------- §P 反解 c1 形状 ----------------
npu_acquire Lchain < /dev/null
npu_fp
echo
echo "=== §P 形状反解：目标 22.340 µs ==="
echo -e 'n\tfill\tt_min\tt_med' > $REP/p_sweep.tsv
M=75; KK=32; DD=3; DT=fp32
V=/workspace/dsh/variants/v373-ntab
I=$V/install/vendors/customize
MD5=$(cut -d' ' -f1 $V/MD5.txt)
for n in 256 512 1024 2048; do
  for fl in 1.0 0.5 0.145; do
    B=$S/bins/P_${n}_${fl}
    mkdir -p $B; rm -f $B/ref.bin
    $PY $S/oracle4.py $M $KK $n $DD 0.0 $B $DT $fl > $B/o.log 2>&1
    R=$(cat $B/r.txt 2>/dev/null)
    [ -z "$R" ] && { echo "n=$n fill=$fl ORACLE FAIL"; continue; }
    o=$(VAR_NAME=v373 VAR_MD5=$MD5 ASCEND_CUSTOM_OPP_PATH=$I LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64 \
        timeout 600 $S/driver2 $M $KK $n $DD $R 30 $B $DT 2>&1)
    mn=$(echo "$o"|sed -n 's/.*min=\([0-9.]*\).*/\1/p')
    md=$(echo "$o"|sed -n 's/.*median=\([0-9.]*\).*/\1/p')
    vf=$(echo "$o"|sed -n 's/.*verify=\([A-Z]*\).*/\1/p')
    echo "n=$n fill=$fl r=$R -> min=$mn med=$md $vf"
    echo -e "$n\t$fl\t$mn\t$md" >> $REP/p_sweep.tsv
    npu_fp
  done
done
PICK=$(awk -F'\t' 'NR>1 && $3>0 {d=$3-22.340; if(d<0)d=-d; if(d<best||best==""){best=d; line=$0}} END{print line}' $REP/p_sweep.tsv)
echo "PICK = $PICK"
PN=$(echo "$PICK"|cut -f1); PF=$(echo "$PICK"|cut -f2)

# ---------------- 实验 L ----------------
echo
echo "########## L 三臂裁决  shape m=$M K=$KK n=$PN D=$DD $DT fill=$PF ##########"
B=$S/bins/L_pick; mkdir -p $B; rm -f $B/ref.bin
$PY $S/oracle4.py $M $KK $PN $DD 0.0 $B $DT $PF > $B/o.log 2>&1
R=$(cat $B/r.txt)
echo "r=$R"
: > $REP/l_mirror.tsv
runarm() {
  local arm=$1 V
  case $arm in
    A) V=/workspace/dsh/variants/v373-ntab ;;
    B) V=/workspace/dsh/variants/mirrorB ;;
    C) V=/workspace/dsh/variants/mirrorC ;;
  esac
  local I=$V/install/vendors/customize
  local MD5=$(cut -d' ' -f1 $V/MD5.txt)
  VAR_NAME=$arm VAR_MD5=$MD5 ASCEND_CUSTOM_OPP_PATH=$I LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64 \
  timeout 900 $S/driver2 $M $KK $PN $DD $R 30 $B $DT 2>&1
}
for r in 1 2 3 4 5 6 7 8 9 10; do
  for arm in A B C; do
    o=$(runarm $arm)
    mn=$(echo "$o"|sed -n 's/.*min=\([0-9.]*\).*/\1/p')
    md=$(echo "$o"|sed -n 's/.*median=\([0-9.]*\).*/\1/p')
    vf=$(echo "$o"|sed -n 's/.*verify=\([A-Z]*\).*/\1/p')
    mm=$(echo "$o"|sed -n 's/.*mismatches=\([0-9-]*\).*/\1/p')
    echo "r=$r $arm min=$mn med=$md $vf mm=$mm"
    echo -e "$r\t$arm\t$mn\t$md\t$vf\t$mm" >> $REP/l_mirror.tsv
  done
  npu_fp
done
npu_release

echo
echo '=== L 汇总 ==='
for arm in A B C; do
  vals=$(awk -F'\t' -v a=$arm '$2==a{print $3}' $REP/l_mirror.tsv | sort -n | tr '\n' ' ')
  med=$(awk -F'\t' -v a=$arm '$2==a{print $3}' $REP/l_mirror.tsv | sort -n | awk '{v[NR]=$1} END{n=NR; if(n==0){print 0} else if(n%2)printf "%.3f", v[(n+1)/2]; else printf "%.3f", (v[n/2]+v[n/2+1])/2}')
  echo "$arm  mins: $vals"
  echo "$arm  median-of-mins = $med"
done
echo "=== h9l done $(date -u +%H:%M:%S) ==="
touch $REP/l_chain.done
