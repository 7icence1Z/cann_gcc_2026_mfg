"""f16mb -- fp16-vs-fp32 vector throughput micro-bench on the DevLab 910B3.

Reuses the *identical* verbatim-CORE shell as build/v414_faith (bn = min(40, m),
same 5 cells, same ABBA driver), but the op project is a separate 5-op one:

    A  verbatim baseline                (hash anchor, must equal the v414 arm-A hash)
    M  + five d2 passes, fp32, 2048 lanes
    N  + five d2 passes, fp16 (half views of RAW), + one half->float cast back
    P  + ONE fp32 pass                  (unit price / linearity check against M)
    Q  + 2 fp32->half casts, five half passes, 1 half->fp32 cast back   (the route)

All four probes are semantically inert, so every arm must hash equal to A.

Stages (each is one remote round-trip; run them in order):
    python -X utf8 -B build/devlab/f16mb/_mb.py stage
    python -X utf8 -B build/devlab/f16mb/_mb.py gen
    python -X utf8 -B build/devlab/f16mb/_mb.py build
    python -X utf8 -B build/devlab/f16mb/_mb.py run [ROUNDS REPS]
    python -X utf8 -B build/devlab/f16mb/_mb.py fetch
    python -X utf8 -B build/devlab/f16mb/_mb.py summary
"""
import csv
import io
import pathlib
import statistics
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "build"))
import _devlab  # noqa: E402
from _v414_putbig import putbig  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
RBUILD = "/workspace/dsh/builds/f16mb"
RHARN = "/workspace/dsh/harness/f16mb"
RSCR = "/workspace/dsh/scripts"
RESULTS = HERE / "results"

UPLOAD = ["driver.cpp", "_gen.sh", "_build.sh", "_run.sh", "_runlaunch.sh",
          "radius_faith_tiling.h"]
ARMS = "amnpq"


def _sh(cmd, t=1800):
    print("[sh] %s" % cmd[:160], flush=True)
    res = _devlab.sh(cmd, timeout=t)
    if res.get("rc") != 0:
        print("!! rc=%s\n%s\n%s" % (res.get("rc"), res.get("out", ""), res.get("err", "")))
    return (res.get("out") or "") + (res.get("err") or "")


def stage():
    _sh("mkdir -p %s/files %s" % (RBUILD, RHARN))
    files = list(UPLOAD)
    for a in ARMS:
        files += ["radius_faith_%s.cpp" % a, "radius_faith_%s.host.cpp" % a,
                  "radius_faith_%s.json" % a]
    for f in files:
        putbig(str(HERE / f), "%s/files/%s" % (RBUILD, f))
        print("put", f, flush=True)
    for f in ("_gen.sh", "_build.sh", "_run.sh", "_runlaunch.sh"):
        putbig(str(HERE / f), "%s/%s" % (RSCR, f.replace("_", "_f16mb_", 1)))
        print("put script", f, flush=True)
    putbig(str(HERE / "driver.cpp"), "%s/driver.cpp" % RHARN)
    print("put driver.cpp -> harness", flush=True)
    # reuse the v414-faith datasets verbatim (identical CORE => identical golden)
    _sh("cp -a /workspace/dsh/harness/v414-faith/data_c4 %s/ 2>&1; "
        "cp -a /workspace/dsh/harness/v414-faith/data_c5 %s/ 2>&1; "
        "md5sum %s/data_c4/* %s/data_c5/* | head -20" % (RHARN, RHARN, RHARN, RHARN))
    _sh("ls -l %s %s/files | head -40" % (RHARN, RBUILD))


def gen():
    _sh("bash %s/_f16mb_gen.sh" % RSCR, t=1800)
    _sh("ls -l %s/proj/op_kernel %s/proj/op_host 2>&1 | head -40" % (RBUILD, RBUILD))


def build():
    _sh("rm -f %s/build.done" % RBUILD)
    _sh("setsid nohup bash %s/_f16mb_build.sh > %s/launch.log 2>&1 < /dev/null & "
        "echo launched" % (RSCR, RBUILD))
    for _ in range(90):
        time.sleep(20)
        st = _sh("ls %s/build.done 2>/dev/null; tail -3 %s/build.log 2>/dev/null"
                 % (RBUILD, RBUILD), 120)
        if "build.done" in st:
            break
    _sh("grep -c 'error' %s/build.log; tail -30 %s/build.log; cat %s/build.tail 2>/dev/null"
        % (RBUILD, RBUILD, RBUILD))


def run(rounds=10, reps=30):
    _sh("bash %s/_f16mb_runlaunch.sh %d %d" % (RSCR, rounds, reps))
    for _ in range(60):
        time.sleep(10)
        st = _sh("ls %s/run.done 2>/dev/null; wc -l %s/run.log 2>/dev/null"
                 % (RHARN, RHARN), 120)
        if "run.done" in st:
            break
    _sh("head -3 %s/run.log; grep -E 'g++ rc=|RESULT|driver rc=|FATAL|error:' %s/run.log"
        % (RHARN, RHARN))


def fetch():
    RESULTS.mkdir(parents=True, exist_ok=True)
    _devlab.get("%s/run.log" % RHARN, str(RESULTS / "run.log"))
    for ds in ("c4",):
        for tag in ("r0002", "r0020"):
            r = "%s/timing_%s_%s.csv" % (RHARN, ds, tag)
            try:
                _devlab.get(r, str(RESULTS / ("timing_%s_%s.csv" % (ds, tag))))
                print("got", r, flush=True)
            except Exception as e:  # noqa: BLE001
                print("miss", r, e, flush=True)


def summary():
    for ds, tag in (("c4", "r0002"), ("c4", "r0020")):
        p = RESULTS / ("timing_%s_%s.csv" % (ds, tag))
        if not p.exists():
            continue
        rows = list(csv.DictReader(open(p)))
        d = {}
        for x in rows:
            d.setdefault(x["arm"], []).append(float(x["us"]))
        med = {k: statistics.median(v) for k, v in d.items()}
        A = med["A"]
        print("== %s %s   A=%.3f us  n=%d" % (ds, tag, A, len(d["A"])))
        for c in "AMNPQ":
            if c not in med:
                continue
            print("   %s %9.3f us  r=%.4f  d=%+8.3f us" % (c, med[c], med[c] / A, med[c] - A))
        if "M" in med and "P" in med:
            print("   P->M linearity: (M-A)/(P-A) = %.3f  (expect ~5)"
                  % ((med["M"] - A) / (med["P"] - A)))
        if "N" in med and "M" in med:
            print("   fp16/fp32 five passes: (N-A)/(M-A) = %.3f"
                  % ((med["N"] - A) / (med["M"] - A)))
        if "Q" in med and "M" in med:
            print("   full fp16 route: (Q-A)/(M-A) = %.3f   Q/A = %.4f"
                  % ((med["Q"] - A) / (med["M"] - A), med["Q"] / A))
    lg = RESULTS / "run.log"
    if lg.exists():
        for line in io.open(lg, encoding="utf-8", errors="replace"):
            if line.startswith("RESULT ") or "g++ rc=" in line or "driver rc=" in line:
                print(line.rstrip()[:400])


if __name__ == "__main__":
    st = sys.argv[1] if len(sys.argv) > 1 else "summary"
    if st == "stage":
        stage()
    elif st == "gen":
        gen()
    elif st == "build":
        build()
    elif st == "run":
        run(int(sys.argv[2]) if len(sys.argv) > 2 else 10,
            int(sys.argv[3]) if len(sys.argv) > 3 else 30)
    elif st == "fetch":
        fetch()
    elif st == "summary":
        summary()
    else:
        raise SystemExit("unknown stage " + st)
