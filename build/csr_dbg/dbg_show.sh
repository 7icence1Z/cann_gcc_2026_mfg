#!/bin/bash
for f in /tmp/dbgA.c4j.log /tmp/dbgA.c5j.log /tmp/dbgA.c6j.log; do
  echo "@@ $f"
  tail -8 $f
done
