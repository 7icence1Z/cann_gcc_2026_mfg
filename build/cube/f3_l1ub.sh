#!/bin/bash
VER=/usr/local/Ascend/cann-9.2.1/aarch64-linux
echo "=== c220 里有没有 L1->UB 的搬运实现 ==="
grep -rn "L1ToUB\|C1ToUB\|L12UB" $VER/asc/impl 2>/dev/null | grep -i "c220\|common" | head -15
echo "--- 全树搜（不限 c220） ---"
grep -rln "L1ToUB\|C1ToUB" $VER/asc 2>/dev/null | head -10
echo "=== DataCopy 支持的位置对（c220） ==="
grep -rn "TPosition::C1.*TPosition::VECCALC\|C1, TPosition::VECCALC\|C1ToVECCALC" $VER/asc/impl 2>/dev/null | head -10
echo "=== 3510 的 L0C2UB 实现体用什么指令 ==="
sed -n '643,700p' $VER/asc/impl/basic_api/dav_3510/kernel_operator_fixpipe_impl.h
