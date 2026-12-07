#!/bin/bash
# grid.sh —— 真机**语义网格**（fp16 / D=2 / 单批，全部带 oracle），每档 1 发
#   三类：M*（m 扫 1..200，K=64 n=4096）、N*（n 扫 256..16385，m=48 K=64）、K*（K 扫 1..128，m=64 n=4096）
set +e
R=/workspace/dsh/wr/ab
cd $R
LIST="$*"
[ -z "$LIST" ] && LIST=$(ls -d $R/fx_c3g* 2>/dev/null | sed 's|.*/fx_||' | tr '\n' ' ')
echo "== grid: $(echo $LIST | wc -w) 档 =="
for fx in $LIST; do
  bash $R/rep.sh v574 $fx v574 1 2>&1 | grep '^fx=' | head -1
done
echo "== grid md5 对照（本地 golden md5 = 期望）=="
for fx in $LIST; do
  want=$(md5sum $R/fx_$fx/ref.bin 2>/dev/null | cut -d' ' -f1)
  got=$(ls $R/rep_${fx}_v574/*.bin 2>/dev/null | head -1 | xargs -r md5sum | cut -d' ' -f1)
  if [ "$want" = "$got" ]; then echo "OK  $fx"; else echo "BAD $fx want=$want got=$got"; fi
done
echo "== grid DONE =="
