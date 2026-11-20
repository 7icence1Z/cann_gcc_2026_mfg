#!/bin/bash
# r9 — 看 r8 进度（自脱离脚本）
set +e
R=/workspace/dsh/reports/det
[ -f $R/r8.done ] && echo "r8.done YES" || echo "r8.done NO"
echo "=== log ==="; tail -30 $R/r8.log 2>/dev/null
echo "=== procs ==="; ps -ef | grep -E 'driver2|r8_' | grep -v grep | head -3
echo "=== tsv rows ==="; wc -l $R/r8.tsv 2>/dev/null
awk -F'\t' 'NR>1{printf "%-9s rd=%s %s med=%7s min=%7s rc=%s %s mm=%s out=%s\n",$1,$2,$3,$15,$16,$12,$13,$14,$18}' $R/r8.tsv 2>/dev/null | tail -24
echo "=== fp ==="; tail -4 $R/r8.fp 2>/dev/null
