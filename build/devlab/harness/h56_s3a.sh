#!/bin/bash
# h56 — S3 probe: does a large pre-allocated pad (full UB) hang or fail?
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source /workspace/dsh/harness/repro/sweep_lib.sh
R25() {
  LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH \
  ASCEND_CUSTOM_OPP_PATH=$I:$ASCEND_CUSTOM_OPP_PATH \
      timeout 20 $H/driver "$@" 2>&1 | grep -E 'RESULT|MSG'
  echo "   [exit=$? (124=timeout)]"
}
echo "--- padkb=32 mode=1 ---";  R25 1 2048 64 32 20 0
echo "--- padkb=64 mode=1 ---";  R25 1 2048 64 64 20 0
echo "done"
