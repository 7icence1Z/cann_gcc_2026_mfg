#!/bin/bash
# r7 — 看 r5（§0 两臂）到底跑出多少：TSV 是否存在、锁是否还在、driver2 是否还活着。
set +e
R=/workspace/dsh/reports/det
echo "=== flags ==="
[ -f $R/dt0.done ] && echo "dt0.done YES" || echo "dt0.done NO"
echo "=== lock ==="; cat /workspace/dsh/npu.lock/owner 2>/dev/null || echo "lock free"
echo "=== procs ==="; ps -ef | grep -E 'driver2|r5_ab0|r1[0-9]_' | grep -v grep | head -5
echo "=== tsv ==="; [ -f $R/dt0_ab.tsv ] && wc -l $R/dt0_ab.tsv || echo "no tsv"
echo "=== fp ==="; cat $R/fp.log 2>/dev/null | head -8
echo "=== rows (median only) ==="
awk -F'\t' 'NR==1{next} {printf "%s rd=%s %s med=%s min=%s mean=%s rc=%s ver=%s mm=%s\n",$1,$2,$3,$16,$17,$18,$13,$14,$15}' $R/dt0_ab.tsv 2>/dev/null | head -40
echo "=== summary ==="
awk -F'\t' 'NR>1 && $16!="NA" {if($3=="A"){sa+=$16;na++}else{sb+=$16;nb++}} END{printf "A n=%d sum=%.3f  B n=%d sum=%.3f\n",na,sa,nb,sb}' $R/dt0_ab.tsv 2>/dev/null
