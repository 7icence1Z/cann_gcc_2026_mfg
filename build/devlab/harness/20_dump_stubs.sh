#!/bin/bash
# 20 — dump the generated AddCustom stubs so the harness can overwrite them
set +e
B=/workspace/dsh/builds/harness-addcustom/proj
for f in CMakePresets.json op_kernel/add_custom_tiling.h op_kernel/add_custom.cpp op_host/add_custom.cpp; do
  echo "================ $f ================"
  cat $B/$f
done
