#!/bin/bash
set +e
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
echo "== platform configs =="
ls $AH/compiler/data/platform_config/ 2>/dev/null | head -30
for s in ascend910b2 ascend910b3; do
  f=$AH/compiler/data/platform_config/$s.ini
  echo "---- $s"
  [ -f "$f" ] && grep -i -E "ub_size|ai_core_cnt|vector_core_cnt|cube_core|core_num|SoC|Short_SoC" $f | head -20
done
echo "== ascend910b ini (generic) =="
grep -i -E "ub_size|core_cnt" $AH/compiler/data/platform_config/ascend910b.ini 2>/dev/null | head
echo "== npu-smi board info =="
npu-smi info -t board -i 3 2>&1 | head -20
echo "== rt UB: check ascendc soc version headers =="
grep -rn "UB_SIZE\|ub_size" $AH/ascendc/include/basic_api/impl/*.h 2>/dev/null | head -10
