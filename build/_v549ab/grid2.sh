#!/bin/bash
# grid2.sh —— 第二轮网格跑数（远端现成的夹具，每档 1 发），末尾按 OUTBIN md5 vs ref md5 判 OK/BAD
set +e
R=/workspace/dsh/wr/ab
cd $R
LIST=$(ls -d $R/fx_c3s* $R/fx_c3L* $R/fx_c3B* $R/fx_c3M2000 2>/dev/null | sed 's|.*/fx_||' | tr '\n' ' ')
N=$(echo $LIST | wc -w)
echo "== grid2: $N 档 =="
for fx in $LIST; do
  echo "--- $fx ---"
  bash $R/rep.sh v574 $fx v574 1 2>&1 | grep -E '^(1 rc=|== md5)'
done
echo "== grid2 md5 对照 =="
for fx in $LIST; do
  want=$(md5sum $R/fx_$fx/ref.bin 2>/dev/null | cut -d' ' -f1)
  got=$(ls $R/rep_${fx}_v574/1.bin 2>/dev/null | xargs -r md5sum | cut -d' ' -f1)
  if [ "$want" = "$got" ]; then echo "OK  $fx"; else echo "BAD $fx want=$want got=$got"; fi
done
echo "== grid2 DONE =="
