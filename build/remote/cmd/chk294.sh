#!/usr/bin/env bash
# chk294.sh —— v294-ptrcheck 的 CPU UT 逐槽体检（只做结构判据，不比对语义参考）
#
# 探针门控与 kernel 一致: probe = !(bx<=1 && by<=1 && m*k==2400)
#   probe 开  ⇒ 全部行1 必须是 -2，全部行0 必须是 i（本地 ptr 由构造生成 ⇒ pytrue 恒真）
#   probe 关  ⇒ 行1 一个 -2 都不许出现，行0 也不该是 -2（走 v218 原路径）
#   两种情形: 7777 哨兵一个都不许留（= 漏写）
set -u
D="${1:-/mnt/workspace/radius_ut/out}"
if [ ! -d "$D" ]; then
  D=$(find /mnt/workspace/radius_ut -maxdepth 4 -name '*.out.txt' 2>/dev/null | head -1 | xargs -r dirname)
fi
echo "OUTDIR=$D  FILES=$(ls -1 "$D"/*.out.txt 2>/dev/null | wc -l)"
printf '%-24s %-6s %-6s %-7s %-7s %-6s %-6s\n' FILE PROBE SLOTS V0ROW0 V1ROW1 UNWRIT BASE
TOT=0
for f in "$D"/*.out.txt; do
  [ -e "$f" ] || { echo "没有 $D/*.out.txt"; exit 3; }
  awk -v F="$(basename "$f")" '
    /^CASE/ {
      bx=-1; by=-1; m=-1; k=-1; E=-1;
      for (t=2; t<=NF; t++) {
        split($t, kv, "=");
        if (kv[1]=="bx") bx=kv[2]+0;
        if (kv[1]=="by") by=kv[2]+0;
        if (kv[1]=="m")  m=kv[2]+0;
        if (kv[1]=="k")  k=kv[2]+0;
        if (kv[1]=="E")  E=kv[2]+0;
      }
      probe = !(bx<=1 && by<=1 && m*k==2400);
      next
    }
    /^SLOT/ {
      s=$2+0; r0=$3+0; r1=$4+0;
      i=int(s/k);
      if (r0==7777 || r1==7777) u++;
      if (probe) {
        if (r1 != -2) a++;
        if (r0 != i)  b++;
      } else {
        if (r1 == -2) c++;
        if (r0 == -2) c++;
      }
      n++;
    }
    END {
      printf "%-24s %-6d %-6d %-7d %-7d %-6d %-6d\n", F, probe, n, b, a, u, c;
      exit ((a+b+c+u) ? 1 : 0)
    }
  ' "$f" || TOT=$((TOT+1))
done
echo "VIOL_CASES=$TOT"
[ "$TOT" -eq 0 ] && echo "CHK294 PASS" || echo "CHK294 FAIL"
exit "$TOT"
