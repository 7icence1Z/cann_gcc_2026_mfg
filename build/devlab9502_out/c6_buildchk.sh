#!/bin/bash
cat /workspace/run_9502/logs/build_v2600c6c.progress
echo "-- build log tail --"
tail -15 /workspace/run_9502/inst/v2600c6c/logs/build.log
echo "-- so --"
ls -l /workspace/run_9502/inst/v2600c6c/install/vendors/customize/op_api/lib/libcust_opapi.so
md5sum /workspace/run_9502/inst/v2600c6c/install/vendors/customize/op_api/lib/libcust_opapi.so
