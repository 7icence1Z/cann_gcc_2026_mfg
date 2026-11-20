#!/bin/bash
set +e
R=/workspace/dsh/reports/det
echo "=== r8 汇总行 ==="; grep -E '^  ==>' $R/r8.log
echo "=== r12 汇总行 ==="; grep -E '^  ==>' $R/r12.log
echo "=== r8 §0 两臂 OUTBIN 同/异（前 6 组）==="; sed -n '/§0 两臂 OUTBIN/,/^\[/p' $R/r8.log | head -14
echo "=== dt0 各形状 A/B ==="; grep -E '^  ==>' $R/dt0.done 2>/dev/null; ls -l $R/*.done | awk '{print $9}'
echo "=== lock ==="; cat /workspace/dsh/npu.lock/owner 2>/dev/null || echo "lock free"
echo "=== 24hex 计数（包内）==="
grep -rEo '\b[0-9a-fA-F]{24}\b' /workspace/dsh/variants/v380-notab 2>/dev/null | wc -l
