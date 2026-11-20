#!/bin/bash
# hzb — ① 汇总已有 A/B 的 OUTBIN md5（D=2 五档） ② 补一个 D=3 对照格。
set +e
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
S=/workspace/dsh/bin
REP=/workspace/dsh/reports
PY=/usr/local/python3.12.16/bin/python3
source $S/npu.sh
echo "##### D=2 各档 OUTBIN md5（10 个文件 = 5 轮 x 2 臂，同 hash = 逐字节相同）#####"
for f in $(ls $S/bins/C3_*/out_*.bin 2>/dev/null | sed 's#/out_.*##' | sort -u); do
  t=$(basename $f); a=$(md5sum $f/out_A_*.bin | awk '{print $1}' | sort -u | tr '\n' ' ')
  b=$(md5sum $f/out_B_*.bin | awk '{print $1}' | sort -u | tr '\n' ' ')
  na=$(ls $f/out_A_*.bin | wc -l); nb=$(ls $f/out_B_*.bin | wc -l)
  if [ "$a" = "$b" ]; then v=同; else v=异; fi
  echo "$t  A($na)=$a B($nb)=$b  => $v"
done
echo
echo "##### D=3 对照（gate 关闭的支路，必须也逐字节相同） #####"
npu_acquire c3d3 < /dev/null
npu_fp
B=$S/bins/C3_D3; mkdir -p $B; rm -f $B/out_*.bin
$PY $S/oracle4.py 33 64 4097 3 0.5 $B fp32 > $B/o.log 2>&1
R=$(cat $B/r.txt); echo "oracle D=3 n=4097 r=$R :: $(head -1 $B/o.log)"
for rd in 1 2 3; do
  for arm in A B; do
    if [ $arm = A ]; then VV=/workspace/dsh/variants/v373-ntab; else VV=/workspace/dsh/variants/v379-c3pack; fi
    I=$VV/install/vendors/customize; MD=$(cut -d' ' -f1 $VV/MD5.txt)
    o=$(VAR_NAME=$arm VAR_MD5=$MD ASCEND_CUSTOM_OPP_PATH=$I LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64 \
        OUTBIN=$B/out_${arm}_$rd.bin timeout 900 $S/driver2 33 64 4097 3 $R 30 $B fp32 2>&1)
    echo "  rd=$rd $arm $(echo "$o"|grep -E 'RUN|TIMING'|tr '\n' ' ')"
    echo "$o" | grep -iE '507035|EZ9999|aivec' | head -2
    npu_fp
  done
done
echo "D=3 md5:"; md5sum $B/out_*.bin | awk '{print "   ",$1}' | sort | uniq -c
npu_release
echo "##### c3 档参考 median（m=33 n=16385 pack / m=800 三档） #####"
awk -F'\t' '{k=$1; if($4=="A"){ta[k]=ta[k]" "$5}else{tb[k]=tb[k]" "$5}} END{for(k in ta) print k" A:"ta[k]" | B:"tb[k]}' $REP/c3pack_ab.tsv $REP/probe2_abg.tsv | sort | grep -E 'n16385|n4097|n2048'
