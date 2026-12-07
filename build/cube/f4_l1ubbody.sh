#!/bin/bash
VER=/usr/local/Ascend/cann-9.2.1/aarch64-linux
F=$VER/asc/impl/basic_api/dav_c220/kernel_operator_data_copy_impl.h
echo "=== DataCopyL12UBImpl body (L236-300) ==="
sed -n '236,300p' $F
echo "=== 3510 L0C->UB 是否只在 AIC 上用（说明是 AIC 指令） ==="
grep -n "FixpipeL0cToUB" $VER/asc/impl/basic_api/dav_3510/kernel_operator_fixpipe_impl.h | head -5
