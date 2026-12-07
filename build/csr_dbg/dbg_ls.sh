#!/bin/bash
set +e
R=/workspace/run_9502
echo "== root =="
ls -la $R | head -40
echo "== inst =="
ls -la $R/inst | head -40
echo "== reports =="
ls -la $R/reports | head -40
echo "== bin =="
ls -la $R/bin | head -40
echo "== tmp dbg =="
ls -la /tmp | grep -i dbg | head -40
