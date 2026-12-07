#!/bin/bash
# pf.sh <tag> -- compile preflight: build + error/warning/cst scan
set +e
TAG=${1:-v2152}
R=/workspace/run_9502
V=$R/inst/$TAG
L=$V/logs/build.log
OUT=$R/reports/${TAG}_preflight
mkdir -p $OUT
O=$OUT/preflight.log
: > $O

bash $R/build.sh $R/src/$TAG $TAG >> $O 2>&1
cat $R/logs/build_$TAG.progress >> $O

echo "@@@ ERROR LINES @@@" >> $O
grep -c "error" $L >> $O 2>&1
grep -in "error" $L | head -30 >> $O 2>&1

echo "@@@ WARNING LINES @@@" >> $O
grep -c "warning" $L >> $O 2>&1
grep -in "warning" $L | head -30 >> $O 2>&1

echo "@@@ CST STACK LINES @@@" >> $O
grep -inE "cst|scalar stack|stack size|spill" $L | head -40 >> $O 2>&1

echo "@@@ LOG SIZE @@@" >> $O
wc -l $L >> $O 2>&1
tail -25 $L >> $O 2>&1
echo "@@@ PF DONE @@@" >> $O
