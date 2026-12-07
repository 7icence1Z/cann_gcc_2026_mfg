#!/bin/bash
set +e
P=/usr/local/Ascend/cann-9.2.1/aarch64-linux/data/platform_config
echo "=== diff B2 vs B3 ==="
diff $P/Ascend910B2.ini $P/Ascend910B3.ini
echo "=== B2 ub/core keys ==="
grep -i -n "ub_size\|core_num\|ai_core_cnt\|vector_core\|cube_core\|SoC_Version\|Short_SoC" $P/Ascend910B2.ini
echo "=== B3 ub/core keys ==="
grep -i -n "ub_size\|core_num\|ai_core_cnt\|vector_core\|cube_core\|SoC_Version\|Short_SoC" $P/Ascend910B3.ini
