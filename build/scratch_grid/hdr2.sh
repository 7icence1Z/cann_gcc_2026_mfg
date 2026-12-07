#!/bin/bash
H=/usr/local/Ascend/cann-9.2.1/aarch64-linux/asc
echo "===== src0BlockStride definition ====="
grep -rn "src0BlockStride" $H --include=*.h 2>/dev/null | head -8
echo "===== struct body ====="
G=$(grep -rl "src0BlockStride;" $H --include=*.h 2>/dev/null | head -3)
echo "G=$G"
for f in $G ; do echo "----- $f -----"; sed -n "/GatherMaskParams/,/};/p" $f | head -30 ; done
echo "===== CompareScalar ====="
grep -rn "inline void CompareScalar" -A4 $H/include --include=*.h 2>/dev/null | head -24
echo "===== CreateVecIndex ====="
grep -rn "inline void CreateVecIndex" -A3 $H/include --include=*.h 2>/dev/null | head -12
echo "===== ArithProgression ====="
grep -rn "inline void ArithProgression" -A3 $H/include --include=*.h 2>/dev/null | head -14
echo "===== DONE ====="