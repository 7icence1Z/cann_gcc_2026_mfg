#!/bin/bash
set +e
echo "@@ search roots"
ls -d /root/ascend/log 2>/dev/null
ls -t /root/ascend/log/*/ 2>/dev/null | head
echo "@@ find pc start"
grep -rla "pc start" /root/ascend/log 2>/dev/null | head -5
echo "@@ /tmp direct logs"
ls -t /tmp/dbgA.*.log
echo "@@ c4j MSG context"
grep -a -A3 -B3 "EZ9999" /tmp/dbgA.c4j.log | head -30
