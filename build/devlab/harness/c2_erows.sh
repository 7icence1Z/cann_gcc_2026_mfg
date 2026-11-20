#!/bin/bash
set +e
S=/workspace/dsh/c2
echo "done=$([ -f $S/ab.done ] && echo YES || echo no) rows=$(wc -l < $S/ab.tsv)"
awk -F'\t' 'NR==1 || $4 ~ /^(E|U2k)/ {printf "%-6s %-6s p%s %-10s n=%-5s bx=%-5s K=%-3s min=%-7s p10=%-7s %s\n",$4,$2,$1,$3,$5,$6,$7,$14,$15,$10}' $S/ab.tsv | sort -k1,1 -k2,2 -k3,3 | head -40
