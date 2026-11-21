#!/bin/bash
# Stage ladder (s1|s3 only; s2 upload was blocked by the WAF).
set +e
for s in s1 s3; do
  echo "########## STAGE $s"
  cp -f /workspace/dsh/c6/v452_$s.cpp /workspace/dsh/c6/proj/op_kernel/radius.cpp
  bash /workspace/dsh/scripts/r6_11_build.sh > /tmp/lb_$s.log 2>&1
  echo "build rc=$?  errors=$(grep -cE '\berror\b' /tmp/lb_$s.log)"
  if ! grep -q 'custom_opp_openEuler_aarch64.run generated' /tmp/lb_$s.log; then
    tail -12 /tmp/lb_$s.log
    continue
  fi
  bash /workspace/dsh/scripts/r6_12_install.sh > /tmp/li_$s.log 2>&1
  echo "install rc=$?"
  bash /workspace/dsh/scripts/r6_13_run.sh > /tmp/lr_$s.log 2>&1
  echo "run rc=$?"
  grep -E 'SHAPE|errcode|errorStr|FAIL aclrt' /tmp/lr_$s.log | head -3
  echo
done
echo "===== LADDER DONE ====="
