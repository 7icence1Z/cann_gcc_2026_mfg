"""Tiny remote-console for the idxrig rig: run one stage and print ALL output.

    python -X utf8 -B build/devlab/idxrig/_do.py <stage> [args...]

stages: put regen buildp run ptail fetch
"""
import sys
import time
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "build"))
import _devlab  # noqa: E402
from _v414_putbig import putbig  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
B = "/workspace/dsh/builds/idxrig"
H = "/workspace/dsh/harness/idxrig"


def sh(c, t=900, show=True):
    r = _devlab.sh(c, timeout=t)
    o = (r.get("out") or "") + (r.get("err") or "")
    if show:
        print("[%s] %s" % (r.get("rc"), o[-6000:]), flush=True)
    return o


def launch(script, done, tmo=600):
    sh("rm -f " + done)
    sh("setsid nohup bash %s > %s/launch.log 2>&1 < /dev/null & echo launched" % (script, B))
    for i in range(int(tmo / 10)):
        time.sleep(10)
        if "build.done" in done and done.endswith("build.done"):
            if sh("ls " + done + " 2>/dev/null", 120, False).strip():
                print("done at %ds" % (10 * (i + 1)), flush=True)
                break
        else:
            if sh("ls " + done + " 2>/dev/null", 120, False).strip():
                print("done at %ds" % (10 * (i + 1)), flush=True)
                break


st = sys.argv[1]
if st == "put":
    for f in ("idxrig_k.cpp", "idxrig.host.cpp", "idxrig_tiling.h", "idxrig.json"):
        putbig(str(HERE / f), B + "/files/" + f)
    putbig(str(HERE / "driver.cpp"), H + "/driver.cpp")
    print("put ok")
elif st == "regen":
    sh("bash /workspace/dsh/scripts/_idxrig_gen.sh")
elif st == "buildp":
    launch("/workspace/dsh/scripts/_idxrig_build.sh", B + "/build.done")
    sh("grep -E BUILD_RC /workspace/dsh/builds/idxrig/build.log | head -2; "
       "grep -E INSTALL_RC /workspace/dsh/builds/idxrig/build.log | head -2; "
       "grep -c 'error' /workspace/dsh/builds/idxrig/build.log; "
       "tail -25 /workspace/dsh/builds/idxrig/build.log")
elif st == "run":
    rounds = sys.argv[2] if len(sys.argv) > 2 else "10"
    reps = sys.argv[3] if len(sys.argv) > 3 else "20"
    sh("rm -f %s/run.done" % H)
    sh("setsid nohup bash /workspace/dsh/scripts/_idxrig_run.sh %s %s > %s/launch.log 2>&1 "
       "< /dev/null & echo launched" % (rounds, reps, H))
    for i in range(60):
        time.sleep(10)
        if sh("ls %s/run.done 2>/dev/null" % H, 120, False).strip():
            print("run done at %ds" % (10 * (i + 1)), flush=True)
            break
    sh("head -60 %s/run.log" % H)
elif st == "ptail":
    sh("tail -60 %s/run.log" % H)
else:
    sh("ls -l %s %s/data" % (H, H))
