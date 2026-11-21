import gzip
import sys
from pathlib import Path

sys.path.insert(0, "build")
import _devlab

SH = """#!/bin/bash
D=/workspace/dsh/harness/idxrig
for R in 1 5 9; do
  S=$(date +%s%N)
  $D/driver $D/data 1 $R > /dev/null 2>&1
  E=$(date +%s%N)
  echo "REPS=$R wall_ms=$(( (E-S)/1000000 ))"
done
"""
p = Path("build/devlab/idxrig/_wall.sh")
p.write_text(SH, encoding="utf-8", newline="\n")
_devlab.put_bytes(gzip.compress(p.read_bytes(), 9), "/workspace/dsh/scripts/_wall.sh.gz")
r = _devlab.sh("gunzip -f /workspace/dsh/scripts/_wall.sh.gz", timeout=120)
print("gunzip", r.get("rc"))
r = _devlab.sh("bash /workspace/dsh/scripts/_wall.sh", timeout=600)
print("rc", r.get("rc"))
print((r.get("out") or "")[:600])
print("ERR", (r.get("err") or "")[:300])
