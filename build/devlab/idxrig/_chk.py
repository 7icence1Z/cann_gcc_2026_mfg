import sys
sys.path.insert(0, "build")
import _devlab

r = _devlab.sh("cat /workspace/dsh/harness/idxrig/run.log", timeout=180)
txt = r.get("out") or ""
for ln in txt.splitlines():
    if ("WS cell" in ln) or ln.startswith("DATA") or ln.startswith("RESULT") or "rc=" in ln:
        print(ln[:220])
print("---- tail ----")
print(txt[-700:])
