#!/bin/bash
B=/usr/local/Ascend/cann-9.2.1/aarch64-linux/asc/impl/basic_api
echo "=== gather impls: which architectures exist ==="
ls -d $B/*/ | sed 's#.*/basic_api/##'
echo "=== dav_c220 gather impl (full, 110 lines) ==="
cat -n $B/dav_c220/kernel_operator_vec_gather_impl.h | sed -n '1,110p'
echo "=== grep offset-domain evidence across all archs ==="
grep -rn "divide by 4\|divide by 2\|divide by 8\|ShiftRights(indexReg" $B/*/kernel_operator_vec_gather_impl.h | head -20
echo "=== 910B arch macros ==="
grep -rn "dav_c220\|dav_3510" /usr/local/Ascend/cann-9.2.1/aarch64-linux/asc/include/basic_api/kernel_macros.h 2>/dev/null | head -5
uname -m; cat /usr/local/Ascend/cann-9.2.1/*/opp/*/opp_util/version.info 2>/dev/null | head -6
