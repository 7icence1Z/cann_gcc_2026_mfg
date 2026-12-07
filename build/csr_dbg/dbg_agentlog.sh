#!/bin/bash
set +e
L=/tmp/agent.log
echo "== size =="; ls -l $L
echo "== count pc start =="; grep -c "pc start" $L
echo "== unique pc starts =="; grep -o "pc start: 0x[0-9a-f]*, current: 0x[0-9a-f]*" $L | sort | uniq -c | sort -rn | head -20
echo "== unique error strings =="; grep -o "errorStr: [^.]*" $L | sort | uniq -c | sort -rn | head
echo "== RUN rc=507035 lines =="; grep -n "rc=507035\|rc=507" $L | head -20
echo "== c4_j / c5_j mentions =="; grep -n "c4_j\|c5_j" $L | tail -30
