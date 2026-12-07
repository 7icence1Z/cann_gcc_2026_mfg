#!/bin/bash
set +e
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
echo "== gather headers =="
find $AH/ascendc/include -iname "*gather*" | head -20
echo "== grep srcOffset in gather intf =="
for f in $(find $AH/ascendc/include -iname "*gather*"); do
  echo "---- $f"
  grep -n "srcOffset\|byte\|Byte\|offset" $f | head -30
done
