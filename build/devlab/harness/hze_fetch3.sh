#!/bin/bash
set +e
REP=/workspace/dsh/reports
echo "########## probe3.tsv (75 rows) ##########"
cat $REP/probe3.tsv
echo "########## summary block ##########"
awk -F'\t' '{k=$1" m="$2" "$4; s[k]+=$5; n[k]++;
   sm[k]+=$9; if($9!="" && ($9+0<mnm[k] || n[k]==1)) mnm[k]=$9+0; if($9+0>mxm[k]) mxm[k]=$9+0}
 END{for(k in s) printf "%s\t%.3f\t%.3f\n", k, s[k]/n[k], sm[k]/n[k]}' $REP/probe3.tsv | sort
echo "########## Q3 raw + Q1 raw ##########"
awk -F'\t' '$1=="Q3"||$1=="Q1"{printf "%s m=%s rd=%s %-8s med=%-7s min=%-7s max=%s\n",$1,$2,$3,$4,$5,$9,$10}' $REP/probe3.tsv
