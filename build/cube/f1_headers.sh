#!/bin/bash
# 本机核实：Fixpipe L0C->UB 这条路在 910B2 + CANN 9.2.1 上到底有没有实现。
# 判据：找到 FixpipeL0C2UB 的实现体，看它是真搬运还是 (void) 空桩。
VER=/usr/local/Ascend/cann-9.2.1/aarch64-linux
echo "=== VER ==="
ls -d $VER 2>/dev/null || echo "MISSING $VER"
echo "=== ascend-toolkit realpath ==="
ls -d /usr/local/Ascend/ascend-toolkit/latest 2>/dev/null
echo "=== grep FixpipeL0C2UBImpl (definitions) ==="
grep -rln "FixpipeL0C2UB" $VER/asc 2>/dev/null | head -20
echo "=== bodies ==="
grep -rn "FixpipeL0C2UB" $VER/asc 2>/dev/null | head -40
echo "=== soc version ==="
grep -rn "dav-c220\|dav-c310\|DAV_C220" $VER/asc/include/impl/utils/sys_macros_impl.h 2>/dev/null | head -10
echo "=== chip name from driver ==="
cat /usr/local/Ascend/driver/version.info 2>/dev/null | head -5
