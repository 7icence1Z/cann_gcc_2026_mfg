echo '=== ab378 dense: FINAL ratios (median) ==='
awk -F'\t' '$1=="P4"||$1=="P5"{printf "%-3s %-5s n=%-6s ratio=%s min=%s\n",$1,$9,$8,$17,$18}' /workspace/dsh/reports/ab378.tsv
echo
echo '=== ab378s sparse progress ==='
grep -E 'G=|rc=' /workspace/dsh/reports/ab378s.progress 2>/dev/null | sed 's/ORACLE dt=[a-z0-9]* //' | tail -60
echo '--- state ---'
ls /workspace/dsh/reports/ab378s.done 2>/dev/null && echo DONE || echo RUNNING
