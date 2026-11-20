#!/bin/bash
S=/workspace/dsh/c2
ls -l $S/s3ph.done 2>&1
echo '== out =='; cat $S/logs/s3ph.out
echo '== tsv =='; cat $S/s3ph.tsv 2>/dev/null
