#!/bin/bash
S=/workspace/dsh/c2
echo '== abcfg.txt =='; cat $S/abcfg.txt
echo '== absweep dirs =='; ls $S/absweep | tr '\n' ' '; echo
echo '== fp16 sweep dirs (sweep2/san) =='; ls $S/sweep2 $S/san 2>/dev/null | tr '\n' ' '; echo
echo '== any fp16 in sweep2.tsv =='; grep -c fp16 $S/sweep2.tsv 2>/dev/null; head -3 $S/sweep2.tsv 2>/dev/null
echo '== fp16 caller scripts =='; grep -rl 'fp16' /workspace/dsh/scripts/*.sh 2>/dev/null | head
