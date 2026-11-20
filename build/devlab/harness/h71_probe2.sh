#!/bin/bash
# h71 — what is the aclnnRadius signature in each staged variant? are the diag variants built?
set +e
echo "=== h71 $(date +%H:%M:%S) ==="
for V in v373-ntab v374-vecidx v376-tailfill v376-wrdiag; do
  D=/workspace/dsh/variants/$V
  echo "--- $V ---"
  cat $D/MD5.txt 2>&1 | cut -c1-40
  echo "src bytes: $(stat -c %s $D/src/op_kernel/radius.cpp 2>&1)"
  echo "has install/op_api/include: $(ls -1 $D/install/vendors/customize/op_api/include 2>/dev/null | tr '\n' ' ')"
  echo "has .run: $(ls -1 $D/proj/build_out/*.run 2>/dev/null | tr '\n' ' ')"
  grep -h -A3 'aclnnRadiusGetWorkspaceSize' $D/install/vendors/customize/op_api/include/aclnn_radius.h 2>/dev/null | head -12
  echo "kernel .o: $(ls -1 $D/install/vendors/customize/op_impl/ai_core/tbe/kernel/*/*/*.o 2>/dev/null | wc -l)"
done
echo "--- which opp is active ---"
ls -ld /usr/local/Ascend/latest 2>&1
echo "--- notes ---"
ls -1 /workspace/dsh/notes 2>/dev/null | tail -20
echo "=== h71 done $(date +%H:%M:%S) ==="
