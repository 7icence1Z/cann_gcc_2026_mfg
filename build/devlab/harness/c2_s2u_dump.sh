#!/bin/bash
cat /workspace/dsh/c2/s2u.tsv
echo "--- markers ---"
ls -l /workspace/dsh/c2/s2ugrid.done /workspace/dsh/c2/s2.tsv 2>&1
tail -4 /workspace/dsh/c2/logs/s2u.progress
