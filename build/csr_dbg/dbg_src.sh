#!/bin/bash
set +e
R=/workspace/run_9502
echo "== top =="
ls -d $R/*/ 2>/dev/null
echo "== src dirs with radius.cpp =="
find $R -maxdepth 3 -name radius.cpp -newer /tmp/dbg_dump.sh -o -maxdepth 3 -name radius.cpp | head -20
echo "== inst tags =="
ls $R/inst
echo "== c4_j fixture =="
ls -l $R/reports/judge_fix/c4_j 2>/dev/null
echo "== run cmd from pkgtest =="
grep -n "c4_j\|judge_fix" $R/pkgtest.sh 2>/dev/null | head
ls $R/*.sh 2>/dev/null
