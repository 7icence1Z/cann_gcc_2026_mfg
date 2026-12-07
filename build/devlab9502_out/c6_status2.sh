#!/bin/bash
echo "== $(date +%H:%M:%S) =="
ps -ef | grep -E 'bash .*(c3|ab|driver|build)|python3 .*(oracle|c3)|c3ab' | grep -v grep
echo "-- vec.progress --"
cat /workspace/run_9502/logs/c3ab/vec.progress 2>/dev/null
echo "-- ab3.progress tail --"
tail -6 /workspace/run_9502/logs/c3ab/ab3.progress 2>/dev/null
echo "-- inst v2571yub so --"
ls -l /workspace/run_9502/inst/v2571yub/install/vendors/customize/op_api/lib/libcust_opapi.so 2>&1
echo "-- bin driver3 --"
ls -l /workspace/run_9502/bin/driver3 2>&1
echo "-- av ai cores --"
cat /proc/cpuinfo | grep -c processor
