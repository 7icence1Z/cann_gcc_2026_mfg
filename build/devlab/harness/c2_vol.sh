#!/bin/bash
# volume of the built artefacts: the new tax law is about *kernel load volume*, not source bytes
set +e
for V in v373-ntab s2ub; do
  echo "== $V =="
  D=/workspace/dsh/variants/$V
  echo "  src radius.cpp : $(stat -c %s $D/src/op_kernel/radius.cpp 2>/dev/null)"
  for f in $(find $D/install -name '*.so' 2>/dev/null | sort); do
    echo "  $(stat -c %s $f)  $f"
  done | sort -rn | head -6
done
