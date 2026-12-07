#!/bin/bash
set +e
for f in /tmp/dis0 /tmp/dis1 /tmp/dis2 /tmp/dis3 /tmp/dis4 /tmp/chkcsr /tmp/chkub /tmp/chkb4 /tmp/chkv21 /tmp/chkinst /tmp/chksync; do
  echo "======== $f ========"
  cat "$f"
done
