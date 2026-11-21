#!/bin/bash
# entry_price.sh -- 在 910B3 上给「入口」定价（3 臂，同一 shape 网格）
#   臂 0 = 现网内核（对照）
#   臂 T = 读完 tiling 立刻 return（= 刚发的 v471-earprobe 的 devlab 版）
#   臂 F = 一进核就 return（连 tiling DMA 都不做）
# 差的量：0->T = 「op.Init/SetTiling + 扫描 + 写端」，T->F = tiling 读的价格，F = launch+派发的底
set +e
K=/workspace/dsh/c6/proj/op_kernel/radius.cpp
S=/workspace/dsh/scripts
cp -f $K /tmp/radius_base.cpp || exit 9
echo "=== base md5: $(md5sum $K | cut -d' ' -f1)"

mk () {  # $1 = T|F
  python3 - "$K" "$1" <<'PY'
import io, re, sys
src, mode = sys.argv[1], sys.argv[2]
s = io.open(src, encoding='utf-8').read()
m = re.search(r'GET_TILING_DATA_WITH_STRUCT\s*\(\s*\w+\s*,\s*(\w+)\s*,\s*\w+\s*\)\s*;', s)
if not m:
    sys.exit('NO_TILING_MACRO')
var = m.group(1)
if mode == 'T':
    ins = '    if (%s.m == 0u) { return; }\n    return;\n' % var
    s2 = s[:m.end()] + '\n' + ins + s[m.end():]
else:
    j = s.rindex('\n', 0, m.start()) + 1
    s2 = s[:j] + '    return;\n' + s[j:]
io.open(src, 'w', encoding='utf-8').write(s2)
print('armed %s var=%s len %d -> %d' % (mode, var, len(s), len(s2)))
PY
}

for arm in 0 T F; do
  case $arm in
    0) cp -f /tmp/radius_base.cpp $K ;;
    T) mk T ;;
    F) mk F ;;
  esac
  echo "########## ARM $arm  md5=$(md5sum $K | cut -d' ' -f1)"
  bash $S/r6_11_build.sh > /tmp/eb_$arm.log 2>&1
  echo "build rc=$? errors=$(grep -cE '\berror\b' /tmp/eb_$arm.log)"
  if ! grep -q 'custom_opp_openEuler_aarch64.run generated' /tmp/eb_$arm.log; then
    tail -8 /tmp/eb_$arm.log; continue
  fi
  bash $S/r6_12_install.sh > /tmp/ei_$arm.log 2>&1
  echo "install rc=$?"
  bash $S/r6_13_run.sh > /tmp/er_$arm.log 2>&1
  echo "run rc=$?"
  grep -E 'SHAPE|MISMATCH|errcode|errorStr|FAIL aclrt' /tmp/er_$arm.log | head -10
  echo
done

cp -f /tmp/radius_base.cpp $K
echo "===== RESTORED md5=$(md5sum $K | cut -d' ' -f1) ====="
