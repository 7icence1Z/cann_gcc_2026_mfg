#!/bin/bash
set +e
REP=/workspace/dsh/reports
echo "BDMATRIX $([ -f $REP/bdmatrix.done ] && echo DONE || echo RUNNING) | BUILD5 $([ -f $REP/build5.done ] && echo DONE || echo RUNNING)"
echo "--- bdmatrix log ---"; tail -14 $REP/bdmatrix.log 2>/dev/null
echo "--- bdmatrix tsv ---"; cat $REP/bdmatrix.tsv 2>/dev/null
echo "--- build5 tail ---"; tail -8 $REP/build5.log 2>/dev/null
