#!/bin/bash
F=/usr/local/Ascend/cann-9.2.1/aarch64-linux/asc/impl/basic_api/dav_3510/kernel_operator_vec_gather_impl.h
echo "=== impl B32 block (L98..120) ==="
sed -n '98,120p' $F
echo "=== impl B16 block (L46..60) ==="
sed -n '46,60p' $F
echo "=== intf header doc (L20..52) ==="
sed -n '20,52p' /usr/local/Ascend/cann-9.2.1/aarch64-linux/asc/include/basic_api/kernel_operator_vec_gather_intf.h
