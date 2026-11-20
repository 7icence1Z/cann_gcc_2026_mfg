#!/bin/bash
# r0 — locate the CANN kernel headers that declare DataCopyPad / Gather / GatherMask / Copy.
set +e
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
echo "=== $AH top ==="
ls "$AH" 2>/dev/null
echo
echo "=== candidate headers ==="
find "$AH" \( -name '*data_copy*' -o -name '*gather*' -o -name '*copy*' -o -name '*vec_impl*' \) -name '*.h' 2>/dev/null | head -40
echo
echo "=== where is kernel_operator.h ==="
find "$AH" -name 'kernel_operator.h' 2>/dev/null | head -5
echo
echo "=== gather impl with ShiftRights ==="
grep -rln 'ShiftRights' "$AH" --include=*.h 2>/dev/null | head -10
