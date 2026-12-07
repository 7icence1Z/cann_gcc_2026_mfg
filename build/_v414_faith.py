"""v414-faith: reusable devlab driver for the faithful c4/c5 A/B bench.

Stages (each idempotent):
    python -X utf8 -B build\\_v414_faith.py stage     # upload sources/scripts (+gen)
    python -X utf8 -B build\\_v414_faith.py build     # build.sh + private install, polled
    python -X utf8 -B build\\_v414_faith.py data      # numpy oracle -> x/y/ref_*.bin
    python -X utf8 -B build\\_v414_faith.py run [R P] # compile driver + 4 cells, polled
    python -X utf8 -B build\\_v414_faith.py fetch     # pull run.log, timing csv, caps
    python -X utf8 -B build\\_v414_faith.py summary   # parse RESULT lines -> table

Remote layout (all NEW, nothing pre-existing is touched):
    /workspace/dsh/builds/v414-faith/{files,proj,install,*.log}
    /workspace/dsh/scripts/_v414_*.sh
    /workspace/dsh/harness/v414-faith/{oracle.py,driver.cpp,data_c4,data_c5,data_mb}
"""
import json
import pathlib
import re
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _devlab  # noqa: E402
from _v414_putbig import putbig  # noqa: E402

SRC = HERE / "v414_faith"
RBUILD = "/workspace/dsh/builds/v414-faith"
RHARN = "/workspace/dsh/harness/v414-faith"
RSCR = "/workspace/dsh/scripts"

ARMS = "abcdefghij"
UPLOAD_FILES = [
    (SRC / "radius_faith_tiling.h", RBUILD + "/files/radius_faith_tiling.h"),
] + [
    (SRC / ("radius_faith_%s.cpp" % a), RBUILD + "/files/radius_faith_%s.cpp" % a)
    for a in ARMS
] + [
    (SRC / ("radius_faith_%s.host.cpp" % a), RBUILD + "/files/radius_faith_%s.host.cpp" % a)
    for a in ARMS
] + [
    (SRC / ("radius_faith_%s.json" % a), RBUILD + "/radius_faith_%s.json" % a)
    for a in ARMS
] + [
    (SRC / "_v414_gen.sh", RSCR + "/_v414_gen.sh"),
    (SRC / "_v414_build.sh", RSCR + "/_v414_build.sh"),
    (SRC / "_v414_launch.sh", RSCR + "/_v414_launch.sh"),
    (SRC / "_v414_status.sh", RSCR + "/_v414_status.sh"),
    (SRC / "_v414_run.sh", RSCR + "/_v414_run.sh"),
    (SRC / "_v414_runlaunch.sh", RSCR + "/_v414_runlaunch.sh"),
    (SRC / "oracle.py", RHARN + "/oracle.py"),
    (SRC / "driver.cpp", RHARN + "/driver.cpp"),
]


def run(cmd, timeout=120):
    res = _devlab.sh(cmd, timeout=timeout)
    if res.get("rc") != 0:
        print("!! rc=%s cmd=%s\n%s\n%s" % (res.get("rc"), cmd,
                                           res.get("out", ""), res.get("err", "")))
    return res


def out(cmd, timeout=120):
    return run(cmd, timeout).get("out", "")


def stage():
    run("mkdir -p %s/files %s %s" % (RBUILD, RHARN, RSCR))
    for lp, rp in UPLOAD_FILES:
        r = putbig(str(lp), rp)
        print("  put %-46s %s" % (pathlib.Path(lp).name, r.get("bytes")))
    print(out("bash %s/_v414_gen.sh" % RSCR, 300))


def wait_done(flag, label, timeout=900, every=15):
    t0 = time.time()
    while time.time() - t0 < timeout:
        r = run("ls -l %s" % flag, 30)
        if r.get("rc") == 0:
            print("  %s finished after %.0fs" % (label, time.time() - t0))
            return True
        time.sleep(every)
    print("  %s TIMEOUT after %ss" % (label, timeout))
    return False


def build():
    run("bash %s/_v414_launch.sh" % RSCR, 60)
    wait_done(RBUILD + "/build.done", "build", timeout=1500, every=20)
    print(out("bash %s/_v414_status.sh" % RSCR, 60))


def data():
    print(out("cd %s && python3 oracle.py %s" % (RHARN, RHARN), 900))


def runbench(rounds=10, reps=30):
    run("bash %s/_v414_runlaunch.sh %d %d" % (RSCR, rounds, reps), 60)
    wait_done(RHARN + "/run.done", "run", timeout=3600, every=30)
    print(out("tail -120 %s/run.log" % RHARN, 60))


def fetch():
    dst = SRC / "results"
    dst.mkdir(exist_ok=True)
    for name in ("run.log",):
        _devlab.get(RHARN + "/" + name, str(dst / name))
        print("  got", name, (dst / name).stat().st_size, "B")
    for ds, tag in (("c4", "r0002"), ("c4", "r0020"),
                    ("c5", "r0002"), ("c5", "r0020"), ("mb", "r0020")):
        remote = "%s/data_%s/timing_%s.csv" % (RHARN, ds, tag)
        try:
            _devlab.get(remote, str(dst / ("timing_%s_%s.csv" % (ds, tag))))
        except Exception as e:
            print("  miss", remote, str(e)[:60])


def summary():
    p = SRC / "results" / "run.log"
    if not p.exists():
        print("no", p)
        return
    txt = p.read_text(encoding="utf-8", errors="replace")
    rows = []
    for line in txt.splitlines():
        if not line.startswith("RESULT "):
            continue
        d = {}
        for kv in line[7:].split():
            if "=" in kv:
                k, v = kv.split("=", 1)
                d[k] = v
        rows.append(d)
    if not rows:
        print("no RESULT lines in", p)
        return
    seen = []
    for c in rows[0].get("arms", "AB"):
        if c not in seen:
            seen.append(c)
    arms = seen
    hdr = "%-4s %-6s %9s" % ("ds", "r", "A_med")
    for a in arms:
        hdr += " %8s %6s %8s" % (a + "_med", a + "/A", a + "_min")
    hdr += " %6s" % "bad?"
    print(hdr)
    print("-" * len(hdr))
    for d in rows:
        line = "%-4s %-6s %9.3f" % (d["ds"], d["rtag"], float(d["medA"]))
        bads = []
        for a in arms:
            line += " %8.3f %6.4f %8.3f" % (float(d["med" + a]), float(d["r" + a]),
                                            float(d["min" + a]))
            bads.append(d.get("bad" + a, "?"))
        line += " %6s" % ("/".join(bads))
        print(line)
    for d in rows:
        same = all(d.get("h" + a) == d.get("h" + arms[0]) for a in arms)
        st = "identical" if same else "DIFF"
        print("%-4s %-6s d=%s fp16=%s rc=%s hashes %s: %s" % (
            d["ds"], d["rtag"], d["d"], d["fp16"], d.get("rc"), st,
            " ".join("%s=%s" % (a, d.get("h" + a)) for a in arms)))


STAGES = {"stage": stage, "build": build, "data": data, "fetch": fetch,
          "summary": summary}

if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        print(__doc__)
        raise SystemExit(1)
    st = a[0]
    if st == "run":
        runbench(*(int(x) for x in a[1:3]))
    else:
        STAGES[st]()
