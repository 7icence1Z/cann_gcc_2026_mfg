#!/bin/bash
# c3 同形（m=950 K=64 n=16384 D=2 fp16 **单批**）的「输入类」补测：负坐标 / 远离 0 / 全点重合 / 近全空。
#   本地这套夹具一直是 x,y ∈ [0,1) 连续随机 ⇒ 这四类**从来没上过真机**。
R=/workspace/dsh/wr/ab
cd $R || exit 1
export RADIUS_REF=$R/gen/radius_ref.py
echo "--- gen c3neg ---"
python3 -B $R/gen/gen_c3.py $R/fx_c3neg 950 64 16384 2 1 1 fp16 0.12 wrap-attrlocal-global-scan --shift=-0.5
echo "--- gen c3off ---"
python3 -B $R/gen/gen_c3.py $R/fx_c3off 950 64 16384 2 1 1 fp16 0.12 wrap-attrlocal-global-scan --shift=1000
echo "--- gen c3all1 ---"
python3 -B $R/gen/gen_c3.py $R/fx_c3all1 950 64 16384 2 1 1 fp16 0.12 wrap-attrlocal-global-scan --same
echo "--- gen c3n99 ---"
python3 -B $R/gen/gen_c3.py $R/fx_c3n99 950 64 16384 2 1 1 fp16 0.001 wrap-attrlocal-global-scan
echo "== mb5 gen DONE =="
for nm in c3neg c3off c3all1 c3n99; do
  echo "--- run $nm ---"
  bash $R/rep.sh v574 $nm v574 1 | grep -E '^1 rc='
done
echo "== mb5 DONE =="
