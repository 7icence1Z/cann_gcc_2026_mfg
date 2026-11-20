#!/bin/bash
# r1 — verbatim declarations for DataCopy/DataCopyPad/Gather/GatherMask/Copy (A2/AIV headers).
set +e
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
I=$AH/asc/include
echo "=== intf files ==="
find "$I" -name '*gather*' -o -name '*data_copy*' -o -name '*copy_intf*' -o -name '*vec_copy*' 2>/dev/null | head -20
echo
echo "=== Gather decls ==="
grep -rn 'inline void Gather' "$I" --include=*.h 2>/dev/null | head -20
echo
echo "=== Gather full signatures (with following 3 lines) ==="
for f in $(grep -rl 'inline void Gather' "$I" --include=*.h 2>/dev/null | head -4); do
  echo "--- $f"
  grep -n -A3 'inline void Gather' "$f" | head -60
done
echo
echo "=== DataCopyPad decls ==="
for f in $(grep -rl 'inline void DataCopyPad' "$I" --include=*.h 2>/dev/null | head -4); do
  echo "--- $f"
  grep -n -A3 'inline void DataCopyPad' "$f" | head -80
done
