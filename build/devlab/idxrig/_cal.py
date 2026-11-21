import sys
sys.path.insert(0, "build")
import _devlab

r = _devlab.sh("tail -2 /workspace/dsh/builds/idxrig/build.log; grep -c 'error:' "
               "/workspace/dsh/builds/idxrig/build.log", timeout=180)
print("BUILDCHK", (r.get("out") or "").replace("\n", " | ")[:300])
if "INSTALL_RC=0" not in (r.get("out") or ""):
    print("!! build did not finish OK, stopping")
    sys.exit(1)

r = _devlab.sh("ROUNDS=2 REPS=5 bash /workspace/dsh/scripts/_idxrig_run.sh", timeout=1800)
print("RUN rc=", r.get("rc"))

r = _devlab.sh("cat /workspace/dsh/harness/idxrig/run.log", timeout=180)
txt = r.get("out") or ""
for ln in txt.splitlines():
    if "WS cell=K1" in ln or "WS cell=BASE" in ln:
        print(ln[:200])
print("---- csv ----")
for ln in txt.splitlines():
    if ln.startswith("K14") or ln.startswith("BASE") or ln.startswith("cell,"):
        print(ln[:230])
print("---- tail ----")
print(txt[-300:])
