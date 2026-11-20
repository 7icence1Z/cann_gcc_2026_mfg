#!/bin/bash
S=/workspace/dsh/c2
echo "== done? =="; ls -l $S/nsweep.done 2>/dev/null || echo NOT_YET
echo "== tail =="; tail -6 $S/logs/nsweep.out
echo "== tsv =="; cat $S/nsweep.tsv 2>/dev/null
echo "== progress =="; cat $S/logs/nsweep.progress 2>/dev/null
