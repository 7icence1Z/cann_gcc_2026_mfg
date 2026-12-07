#!/bin/bash
# c3 A/B 进度快照
L=/workspace/run_9502/logs/c3ab
echo "== base.progress"; grep . $L/base.progress 2>/dev/null | sed -n '1,30p'
echo "== vec.progress";  grep . $L/vec.progress  2>/dev/null | sed -n '1,30p'
echo "== build v2571 tail"; sed -n '$p' /workspace/run_9502/logs/build_v2571yub.progress 2>/dev/null
echo "== build v2597 tail"; sed -n '$p' /workspace/run_9502/logs/build_v2597c3.progress 2>/dev/null
echo "== runs"; ls -l $L/*.log 2>/dev/null | sed -n '1,40p'
