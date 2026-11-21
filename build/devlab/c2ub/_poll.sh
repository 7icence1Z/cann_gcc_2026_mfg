#!/bin/bash
set +e
B=/workspace/dsh/builds/c2ub
if [ -f "$B/build.done" ]; then
    echo "DONE yes"
else
    echo "DONE no"
fi
echo "log_lines=$(wc -l < "$B/build.log")"
echo "err=$(cat "$B/errcount.txt")"
echo "--- last 30 of build.log ---"
tail -30 "$B/build.log"
echo "--- build.tail ---"
tail -12 "$B/build.tail"
