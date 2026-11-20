#!/bin/bash
# h83 — install v377-x0cut, verify identity, then launch the 4-group A/B detached.
set +e
REP=/workspace/dsh/reports
V=/workspace/dsh/variants/v377-x0cut
echo "########## install v377-x0cut ##########"
bash /workspace/dsh/scripts/h64_install.sh $V 2>&1 | grep -E 'install rc|\.so$|\.o$|MISSING|SUCCESS'
echo
echo "########## launch A/B ##########"
mkdir -p $REP
rm -f $REP/ab377.done $REP/ab377.tsv
setsid nohup bash /workspace/dsh/scripts/h84_ab4.sh > $REP/ab377.nohup 2>&1 < /dev/null &
sleep 3
ps -ef | grep h84_ab4 | grep -v grep | head -2
echo "--- progress so far ---"
cat $REP/ab377.progress 2>/dev/null | head -10
