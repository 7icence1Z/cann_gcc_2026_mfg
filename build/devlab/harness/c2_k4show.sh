#!/bin/bash
S=/workspace/dsh/c2
ls -l $S/s3pk4.done 2>&1
echo '== out =='; cat $S/logs/k4.out
echo '== tsv =='; cat $S/s3pk4.tsv 2>/dev/null
