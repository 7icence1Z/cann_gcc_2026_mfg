import gzip
import sys
import time
from pathlib import Path

sys.path.insert(0, "build")
import _devlab

BG = """#!/bin/bash
rm -f /workspace/dsh/harness/idxrig/run.done
setsid nohup env ROUNDS=2 REPS=5 bash /workspace/dsh/scripts/_idxrig_run.sh \\
  > /workspace/dsh/harness/idxrig/bg.log 2>&1 &
echo launched
"""

p = Path("build/devlab/idxrig/_runbg.sh")
p.write_text(BG, encoding="utf-8", newline="\n")
_devlab.put_bytes(gzip.compress(p.read_bytes(), 9), "/workspace/dsh/scripts/_runbg.sh.gz")
r = _devlab.sh("gunzip -f /workspace/dsh/scripts/_runbg.sh.gz", timeout=120)
print("gunzip", r.get("rc"))

r = _devlab.sh("bash /workspace/dsh/scripts/_runbg.sh", timeout=120)
print("launch", r.get("rc"), (r.get("out") or "").strip())

for i in range(40):
    time.sleep(20)
    r = _devlab.sh("ls -l /workspace/dsh/harness/idxrig/run.done; tail -1 "
                   "/workspace/dsh/harness/idxrig/bg.log", timeout=120)
    o = (r.get("out") or "")
    print("[%3ds]" % (20 * (i + 1)), o.replace("\n", " | ")[:200])
    if "run.done" in o and "cannot access" not in o:
        break
