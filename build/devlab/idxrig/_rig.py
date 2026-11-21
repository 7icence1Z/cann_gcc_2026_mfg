"""idxrig -- the IDEAL-FULLSCAN micro-bench (lead request, 2026-11-21).

Question: is c4's 12.5x gap to the leader a "scan fewer points" problem, or is it
simply that our per-point inner loop leaks?  This rig prices a *tight* full scan
on the same real machine, with every arm differing from its neighbour by exactly
one mechanism:

    I1  AoS 16 KB load + Gather de-interleave + 5-pass d2 + CompareScalar + GatherMask
    I2  I1 minus GatherMask                     -> the compaction block's price
    I3  SoA 2x8 KB load (no de-interleave) + 5-pass + CS + GatherMask
    I4  I3 minus GatherMask
    I5  I3 minus CS and GatherMask              -> the pure 5-op d2 chain
    I6  one in-place Mul per block              -> unit price of ONE 2048-lane op
    I7  I3 with the block loaded once and reused over all nq queries
    I8  GatherMask alone                        -> its unit price
    I9  CompareScalar alone                     -> its unit price

All arms iterate exactly nq*nb block-units (nb = ceil(n/2048)), so the difference
between two arms is per-block cost x units.  The semantic digest is computed in a
shared prologue and must hash equal across arms (bad=0), and each arm must leave
a non-zero stamp (proves the probe was not optimised away / gated shut).

Stages:  stage | gen | build | run [ROUNDS REPS] | fetch | summary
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
RBUILD = "/workspace/dsh/builds/idxrig"
RHARN = "/workspace/dsh/harness/idxrig"
RSCR = "/workspace/dsh/scripts"
RESULTS = HERE / "results"
NHW = 80   # 80 ms per data file, repeatable LCG

UPLOAD = ["idxrig_k.cpp", "idxrig.host.cpp", "idxrig_tiling.h", "idxrig.json"]
NPTS = 26000


def _sh(cmd, t=1800):
    print("[sh] %s" % cmd[:160], flush=True)
    res = _devlab.sh(cmd, timeout=t)
    if res.get("rc") != 0:
        print("!! rc=%s\n%s\n%s" % (res.get("rc"), res.get("out", ""), res.get("err", "")))
    return (res.get("out") or "") + (res.get("err") or "")


def gen_data():
    """unit-square coordinates, AoS x.bin + SoA xs.bin (x plane then y plane)."""
    import struct
    st = 20261121
    a = st
    vals = []
    for _ in range(2 * NPTS):
        a = (a * 1103515245 + 12345) & 0x7FFFFFFF
        vals.append((a >> 8) / float(0x7FFFFF))
    aos = vals
    soa = vals[0::2] + vals[1::2]
    d = HERE / "data"
    d.mkdir(parents=True, exist_ok=True)
    (d / "x.bin").write_bytes(struct.pack("<%df" % len(aos), *aos))
    (d / "xs.bin").write_bytes(struct.pack("<%df" % len(soa), *soa))
    print("data x.bin=%d xs.bin=%d" % ((d / "x.bin").stat().st_size,
                                       (d / "xs.bin").stat().st_size))
    return d


def stage():
    d = gen_data()
    _sh("mkdir -p %s/files %s/data" % (RBUILD, RHARN))
    for f in UPLOAD:
        putbig(str(HERE / f), "%s/files/%s" % (RBUILD, f))
        print("put", f, flush=True)
    for f in ("_gen.sh", "_build.sh"):
        putbig(str(HERE / f), "%s/%s" % (RSCR, f.replace("_", "_idxrig_", 1)))
    putbig(str(HERE / "_run.sh"), "%s/_idxrig_run.sh" % RSCR)
    putbig(str(HERE / "driver.cpp"), "%s/driver.cpp" % RHARN)
    for f in ("x.bin", "xs.bin"):
        putbig(str(d / f), "%s/data/%s" % (RHARN, f))
        print("put data", f, flush=True)
    _sh("ls -l %s %s/files %s/data | head -40" % (RHARN, RBUILD, RHARN))


def gen():
    _sh("bash %s/_idxrig_gen.sh" % RSCR, t=1800)


def build():
    _sh("rm -f %s/build.done" % RBUILD)
    _sh("setsid nohup bash %s/_idxrig_build.sh > %s/launch.log 2>&1 < /dev/null & "
        "echo launched" % (RSCR, RBUILD))
    for _ in range(60):
        time.sleep(10)
        st = _sh("ls %s/build.done 2>/dev/null; tail -3 %s/build.log 2>/dev/null"
                 % (RBUILD, RBUILD), 120)
        if "build.done" in st:
            break
    _sh("grep -c 'error' %s/build.log; tail -30 %s/build.log; cat %s/build.tail 2>/dev/null"
        % (RBUILD, RBUILD, RBUILD))


def run(rounds=10, reps=20):
    _sh("rm -f %s/run.done" % RHARN)
    _sh("setsid nohup bash %s/_idxrig_run.sh %d %d > %s/launch.log 2>&1 < /dev/null & "
        "echo launched" % (RSCR, rounds, reps, RHARN))
    for _ in range(60):
        time.sleep(10)
        st = _sh("ls %s/run.done 2>/dev/null; wc -l %s/run.log 2>/dev/null"
                 % (RHARN, RHARN), 120)
        if "run.done" in st:
            break
    _sh("head -40 %s/run.log; grep -E 'g\+\+ rc=|RESULT|cell,|driver rc=|FATAL|error:' "
        "%s/run.log | head -40" % (RHARN, RHARN))


def fetch():
    RESULTS.mkdir(parents=True, exist_ok=True)
    _devlab.get("%s/run.log" % RHARN, str(RESULTS / "run.log"))
    print("got run.log", flush=True)


def summary():
    p = RESULTS / "run.log"
    if not p.exists():
        print("no run.log -- fetch first")
        return
    rows = []
    for line in io.open(p, encoding="utf-8", errors="replace"):
        line = line.rstrip("\n")
        if line.startswith("cell,"):
            print(line)
        elif line and line[0].isalpha() and line.count(",") == 11:
            rows.append(line.split(","))
    for r in rows:
        print("%-7s mode=%s nq=%-4s cell=%8s base=%8s d=%9s cyc/u=%8s cyc/pt=%8s "
              "bad=%s stamp=%s" % (r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7], r[10], r[11]))
    d = {r[0]: r for r in rows}
    if "I1" in d and "I2" in d:
        print("\n-- derived --")
        print("GatherMask price (I1-I2)   = %.1f cyc/block" %
              (float(d["I1"][5]) * 1.9e3 - float(d["I2"][5]) * 1.9e3))
        print("GatherMask price (I3-I4)   = %.1f cyc/block" %
              (float(d["I3"][5]) * 1.9e3 - float(d["I4"][5]) * 1.9e3))
        print("de-interleave tax (I1-I3)  = %.1f cyc/block" %
              (float(d["I1"][5]) * 1.9e3 - float(d["I3"][5]) * 1.9e3))
        print("CS price (I4-I5)           = %.1f cyc/block" %
              (float(d["I4"][5]) * 1.9e3 - float(d["I5"][5]) * 1.9e3))
        print("block-reuse gain (I3-I7)   = %.1f cyc/block" %
              (float(d["I3"][5]) * 1.9e3 - float(d["I7"][5]) * 1.9e3))
        i5 = float(d["I5"][5]) * 1.9e3
        i5x16 = float(d["I5x16"][5]) * 1.9e3 / 16.0
        i5x128 = float(d["I5x128"][5]) * 1.9e3 / 128.0
        print("linearity I5 (per query-block): 1x=%.1f 16x=%.1f 128x=%.1f"
              % (i5 / 64.0, i5x16, i5x128))


if __name__ == "__main__":
    st = sys.argv[1] if len(sys.argv) > 1 else "summary"
    if st == "stage":
        stage()
    elif st == "gen":
        gen()
    elif st == "build":
        build()
    elif st == "run":
        run(*(int(x) for x in sys.argv[2:4])) if len(sys.argv) > 3 else run()
    elif st == "fetch":
        fetch()
    else:
        summary()
