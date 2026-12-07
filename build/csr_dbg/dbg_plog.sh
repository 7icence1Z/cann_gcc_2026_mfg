#!/bin/bash
set +e
P=$(ls -t /root/ascend/log/plog/plog-*.log 2>/dev/null | head -3)
echo "@@ plogs: $P"
for f in $P; do
  echo "@@ $f"
  grep -a "pc start\|errorStr\|subErrType\|errcode\|vec error info\|thread:" $f | tail -20
done
echo "@@ fallback device log"
grep -a -h "pc start" /root/ascend/log/plog/*.log 2>/dev/null | tail -6
