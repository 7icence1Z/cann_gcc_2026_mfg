#!/bin/bash
cd /workspace/run_9502
for u in c1 c2 c2b c3 c8 ; do echo "=== $u ===" ; cat reports/bench9/$u/gen.log ; done
echo "--- c3 ls ---"
ls -l reports/bench9/c3/
