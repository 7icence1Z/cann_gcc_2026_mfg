#!/bin/bash
SDK=/usr/local/Ascend/cann-9.2.1
C=$SDK/asc/impl/basic_api/dav_c220
echo "=== v2_impl.h 1-60 (guard / includes) ==="
sed -n '1,60p' $C/kernel_operator_fixpipe_v2_impl.h
echo "=== v2_impl.h 150-260 (L0C2UBImpl) ==="
sed -n '150,260p' $C/kernel_operator_fixpipe_v2_impl.h
echo "=== v2_impl.h 300-400 ==="
sed -n '300,400p' $C/kernel_operator_fixpipe_v2_impl.h
echo "=== who includes v2_impl / fixpipe_impl (c220 select) ==="
grep -rn "kernel_operator_fixpipe_v2_impl.h\|kernel_operator_fixpipe_impl.h" $SDK/asc 2>/dev/null
echo "=== NPU_ARCH for 910B3: grep dav_c220 selection ==="
grep -rn "dav_c220" $SDK/asc/include --include=*.h 2>/dev/null | head -20
