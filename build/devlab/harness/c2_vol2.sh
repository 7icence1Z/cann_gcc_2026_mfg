#!/bin/bash
# kernel object volume (.o) — the tax law is about kernel load volume, so look at the AIV objects
set +e
for V in v373-ntab s2ub; do
  echo "== $V =="
  D=/workspace/dsh/variants/$V
  find $D/install -name '*.o' -printf '%s %p\n' 2>/dev/null | sort -rn | head -4
  find $D/install -path '*kernel*' -name '*.json' -printf '%s %p\n' 2>/dev/null | sort -rn | head -2
done
echo "--- fp16 probe ---"
grep FP16PROBE /workspace/dsh/c2/logs/s2.progress | tail -1
