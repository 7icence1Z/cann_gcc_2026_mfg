#!/bin/bash
# 平局（`d2 == r²`）拷问：整数坐标 + r² 整数 ⇒ 平局对成批存在（本夹具 le/lt 两种金标准差 45.9% 元素）。
#   内核输出若 == le ⇒ 我们用的是 `<=`（与题面/金标准一致）；若 == lt ⇒ 我们用的是 `<`，**那是一个潜在 WA 类**。
R=/workspace/dsh/wr/ab
cd $R || exit 1
export RADIUS_REF=$R/gen/radius_ref.py
for b in le lt; do
  echo "--- gen c3tie_$b ---"
  python3 -B $R/gen/gen_c3.py $R/fx_c3tie_$b 200 64 4096 2 1 1 fp16 5.0 wrap-attrlocal-global-scan --intcoord=64 --band=$b
done
# fp32 对照（同样的整数坐标；fp32 里 d2 精确，平局也精确）
for b in le lt; do
  echo "--- gen c3tie32_$b ---"
  python3 -B $R/gen/gen_c3.py $R/fx_c3tie32_$b 200 64 4096 2 1 1 fp32 5.0 wrap-attrlocal-global-scan --intcoord=64 --band=$b
done
echo "== tie gen DONE =="
for nm in c3tie_le c3tie32_le; do
  echo "--- run $nm ---"
  bash $R/rep.sh v574 $nm v574 1 | grep -E '^1 rc='
done
echo "== tie 判定 =="
for pair in "c3tie_le c3tie_lt" "c3tie32_le c3tie32_lt"; do
  set -- $pair
  a=$(md5sum $R/rep_$1_v574/1.bin | cut -d' ' -f1)
  b=$(md5sum $R/fx_$1/ref.bin | cut -d' ' -f1)
  c=$(md5sum $R/fx_$2/ref.bin | cut -d' ' -f1)
  if [ "$a" = "$b" ]; then echo "LE  $1 (内核 == \`<=\` 金标准)"
  elif [ "$a" = "$c" ]; then echo "LT  $1 (内核 == \`<\` 金标准)  <<< 与题面不一致"
  else echo "NONE $1 out=$a le=$b lt=$c"; fi
done
echo "== tie DONE =="
