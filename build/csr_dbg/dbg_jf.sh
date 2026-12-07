#!/bin/bash
set +e
R=/workspace/run_9502
echo "=== judge_fix tree ==="
ls -lR $R/reports/judge_fix | head -60
echo "=== 507035 in judge_fix ==="
grep -rla "507035" $R/reports/judge_fix 2>/dev/null
echo "=== 507035 anywhere recent ==="
grep -rla "507035" /tmp/*.log $R/reports/msprof_j 2>/dev/null
echo "=== judge_fix logs content ==="
for f in $(ls $R/reports/judge_fix/*/*.log 2>/dev/null | head -20); do echo "---- $f"; grep -a "VARIANT\|CELL\|RUN rc\|TIMING\|MSG:" $f | head -4; done
