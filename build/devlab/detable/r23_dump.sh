#!/bin/bash
# r23 — 只读汇总（不碰 NPU、不跑 driver）：把所有 A/B 的汇总行与 OUTBIN 表抓回来，供写 NOTES。
set +e
R=/workspace/dsh/reports/det
echo "########## §0 dt0_ab 汇总 ##########"
for s in dt0.done; do [ -f $R/$s ] && echo "$s YES" || echo "$s NO"; done
awk -F'\t' 'NR>1{g=$1; if($3=="A"){sa[g]+=$15;na[g]++} else {sb[g]+=$15;nb[g]++}}
  END{for(g in sa) if(na[g]&&nb[g]) printf "  %-8s A=%.2f B=%.2f A-B=%+.2f ratio=%.3f (n=%d/%d)\n", g, sa[g]/na[g], sb[g]/nb[g], sa[g]/na[g]-sb[g]/nb[g], (sa[g]/na[g])/(sb[g]/nb[g]), na[g], nb[g]}' $R/dt0_ab.tsv 2>/dev/null
echo
echo "########## r8 (plane vs v373) ##########"
grep -E '^  ==>' $R/r8.log 2>/dev/null
echo "-- OUTBIN --"; sed -n '/OUTBIN md5 table/,$p' $R/r8.log 2>/dev/null | head -20
echo
echo "########## r12 (六档补齐) ##########"
grep -E '^  ==>' $R/r12.log 2>/dev/null
echo "-- OUTBIN --"; sed -n '/OUTBIN 同/,$p' $R/r12.log 2>/dev/null | head -20
echo
echo "########## r19 (bdim20 实测，供参考) ##########"
grep -E '^  ==>' $R/r19.log 2>/dev/null
echo
echo "########## r8 逐行（d2n2048 需要）##########"
awk -F'\t' 'NR>1 && $1=="d2n2048"{printf "  rd=%s %s med=%7s rc=%s %s mm=%s out=%s\n",$2,$3,$15,$12,$13,$14,$18}' $R/r8.tsv 2>/dev/null
