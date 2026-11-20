#!/bin/bash
set +e
REP=/workspace/dsh/reports
echo "##### c3pack_ab.tsv (tag n rd arm med min mean max rc verify mm) #####"
awk -F'\t' 'NF>10{printf "%s %s r%s %s %s %s %s %s rc=%s %s %s\n",$1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11}' $REP/c3pack_ab.tsv
echo
echo "##### OUTBIN md5 lines from c3pack_ab.log #####"
grep -A3 'OUTBIN md5' $REP/c3pack_ab.log | grep -vE '^--$'
echo
echo "##### probe2_tab.tsv (n rd arm med rc verify mm) #####"
awk -F'\t' '{printf "%s rd%s %s %s %s %s\n",$1,$2,$3,$4,$5,$6}' $REP/probe2_tab.tsv
echo
echo "##### probe2_abg.tsv (tag n rd arm med rc verify mm) #####"
awk -F'\t' '{printf "%s r%s %s %s rc=%s %s %s\n",$1,$3,$4,$5,$6,$7,$8}' $REP/probe2_abg.tsv
echo
echo "##### probe2_abg md5 #####"
grep -A4 'OUTBIN md5\|md5 (' $REP/probe2.log | grep -E '^\s+[0-9]+ ' | head -20
echo
echo "##### oracle fills (m800) #####"
grep -E '^--- m800' $REP/probe2.log
