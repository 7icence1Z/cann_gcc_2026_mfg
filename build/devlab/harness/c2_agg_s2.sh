#!/bin/bash
# aggregate s2.tsv: per (tag,variant) => best min / best p10 over passes, plus verify roll-up
set +e
S=/workspace/dsh/c2
awk -F'\t' '
{
  key = $1 "\t" $3;
  tim = $10;
  n = split(tim, a, " ");
  mn = ""; p10 = "";
  for (i = 1; i <= n; i++) {
    if (a[i] ~ /^min=/) { mn = substr(a[i], 5) }
    if (a[i] ~ /^p10=/) { p10 = substr(a[i], 5) }
  }
  if (!(key in bmin) || (mn != "" && mn + 0 < bmin[key])) { bmin[key] = mn + 0 }
  if (!(key in bp10) || (p10 != "" && p10 + 0 < bp10[key])) { bp10[key] = p10 + 0 }
  if (!(key in vset)) { vset[key] = $8 }
  else if (vset[key] != $8) { vset[key] = vset[key] "/" $8 }
  tag[key] = $1; var[key] = $3;
  if (!(key in seen)) { seen[key] = 1; order[++k] = key }
}
END {
  printf "%-7s %-11s %5s %5s %5s %5s %8s %8s  %s\n", "tag", "variant", "n", "bx", "by", "K", "min", "p10", "verify";
  for (j = 1; j <= k; j++) {
    y = order[j]; split(y, p, "\t");
    printf "%-7s %-11s %5s %5s %5s %5s %8.2f %8.2f  %s\n", tag[y], var[y], "-", "-", "-", "-", bmin[y], bp10[y], vset[y];
  }
}
' $S/s2.tsv
echo "--- rows=$(wc -l < $S/s2.tsv) ---"
