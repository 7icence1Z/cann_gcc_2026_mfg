#!/bin/bash
cd /workspace/run_9502
ls *.py *.sh 2>/dev/null
echo "--- bench9 ---"
ls reports/bench9/
echo "--- c5 gen.log ---"
cat reports/bench9/c5/gen.log
echo "--- c5 files ---"
ls -l reports/bench9/c5/
