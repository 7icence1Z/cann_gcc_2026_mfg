#!/bin/bash
VER=/usr/local/Ascend/cann-9.2.1/aarch64-linux
F=$VER/asc/impl/basic_api/dav_c220/kernel_operator_fixpipe_v2_impl.h
echo "=== $F  (L150-260) ==="
sed -n '150,260p' $F
echo "=== 找 ub 端口的硬件通路：有无 copy_matrix_cc_to_ub 之类的 intrinsic ==="
grep -n "copy_matrix\|cc_to_ub\|CO1\|__ubuf__" $F | head -30
