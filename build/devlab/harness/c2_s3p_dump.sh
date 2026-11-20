#!/bin/bash
cat /workspace/dsh/c2/s3p.tsv
echo "--- markers ---"
ls -l /workspace/dsh/c2/s3pgrid.done /workspace/dsh/c2/s2.tsv 2>&1
tail -4 /workspace/dsh/c2/logs/s3p.progress
