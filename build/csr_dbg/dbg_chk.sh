#!/bin/bash
set +e
R=/workspace/run_9502
ls -l $R/logs/build_dbgP1.done $R/logs/build_dbgP2.done 2>&1 | tail -3
ls -d $R/inst/dbgP1 $R/inst/dbgP2 2>&1
tail -2 /tmp/bP1.log 2>&1
tail -2 /tmp/bP2.log 2>&1
grep -a -E "^RUN" /tmp/dbgP1.s2.log /tmp/dbgP1.c4j.log /tmp/dbgP2.s2.log /tmp/dbgP2.c4j.log 2>&1
