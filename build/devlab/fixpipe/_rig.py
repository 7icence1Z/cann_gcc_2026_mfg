"""fixpipe -- devlab rig for ONE question: what is the effective bandwidth of the
cube (AIC Mmad) output path, L0C -> FixPipe?

Verdict rule (lead, 2026-11-21):  >= 2 TB/s  => the GEMM `radius`
(d2 = |x|^2 - 2x.q + |q|^2) goes on the line;  < 1 TB/s => cube is dead for good;
in between => the 60-min rig answers nothing, the next lever is the MIX tax.

Instrument: in-kernel GetSystemCycle() only.  T(mode=0) is R bare Mmads;
T(mode=1) adds one Fixpipe of a T x T f32 tile every S Mmads; T(mode=2) adds a
DataCopy(UB -> GM) on top.  dT10/bytes = ticks per byte through the FixPipe,
dT21/bytes = ticks per byte through the UB->GM DMA (cross-check: the two unit
costs should be within ~2x of each other).

Stages:  stage | gen | build | run [ROUNDS REPS] | fetch | summary
"""
import gzip
import hashlib
import io
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "build"))
import _devlab  # noqa: E402
from _v414_putbig import putbig  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
RBUILD = "/workspace/dsh/builds/fixpipe"
RHARN = "/workspace/dsh/harness/fixpipe"
RSCR = "/workspace/dsh/scripts"
RESULTS = HERE / "results"
UPLOAD = ["fixpipe_k.cpp", "fixpipe.host.cpp", "fixpipe_tiling.h", "fixpipe.json"]
MN = 64  # a and b are (64,64) fp32 = 16 KB each


def _sh(cmd, t=1800):
    print("[sh] %s" % cmd[:160], flush=True)
    res = _devlab.sh(cmd, timeout=t)
    if res.get("rc") != 0:
        print("!! rc=%s\n%s\n%s" % (res.get("rc"), res.get("out", ""), res.get("err", "")))
    return (res.get("out") or "") + (res.get("err") or "")


def _md5(p):
    return hashlib.md5(pathlib.Path(p).read_bytes()).hexdigest()


def _put_gz(local, remote):
    """WAF 418 above ~13 KB of text => always ship gzip, gunzip remotely, and
    prove the round trip with md5."""
    raw = pathlib.Path(local).read_bytes()
    gz = pathlib.Path(str(local) + ".gz")
    with gzip.GzipFile(filename="", mode="wb", fileobj=open(gz, "wb"), mtime=0) as f:
        f.write(raw)
    putbig(str(gz), remote + ".gz")
    _sh("gunzip -f %s.gz" % remote)
    out = _sh("md5sum %s" % remote)
    want = _md5(local)
    ok = want in out
    print("put %-22s %6d B  md5 %s %s" % (pathlib.Path(local).name, len(raw), want,
                                         "OK" if ok else "MISMATCH"))
    if not ok:
        raise RuntimeError("md5 mismatch for %s: %r" % (remote, out))
    gz.unlink()
    return ok


def gen_data():
    """a, b = (64,64) fp32 deterministic noise.  Content is irrelevant to the
    timing (one L1 load per launch, outside the window) but Mmad needs real input."""
    a = 20261121
    vals = []
    for _ in range(2 * MN * MN):
        a = (a * 1103515245 + 12345) & 0x7FFFFFFF
        vals.append((a >> 8) / float(0x7FFFFF) - 0.5)
    d = HERE / "data"
    d.mkdir(parents=True, exist_ok=True)
    import struct
    (d / "a.bin").write_bytes(struct.pack("<%df" % (MN * MN), *vals[:MN * MN]))
    (d / "b.bin").write_bytes(struct.pack("<%df" % (MN * MN), *vals[MN * MN:]))
    print("data a.bin=%d b.bin=%d" % ((d / "a.bin").stat().st_size,
                                      (d / "b.bin").stat().st_size))
    return d


def stage():
    d = gen_data()
    _sh("mkdir -p %s/files %s/data" % (RBUILD, RHARN))
    for f in UPLOAD:
        _put_gz(HERE / f, "%s/files/%s" % (RBUILD, f))
    for f, dst in (("_gen.sh", "_fixpipe_gen.sh"), ("_build.sh", "_fixpipe_build.sh"),
                   ("_run.sh", "_fixpipe_run.sh")):
        _put_gz(HERE / f, "%s/%s" % (RSCR, dst))
    _put_gz(HERE / "driver.cpp", "%s/driver.cpp" % RHARN)
    for f in ("a.bin", "b.bin"):
        _put_gz(d / f, "%s/data/%s" % (RHARN, f))
    _sh("ls -l %s %s/files %s/data | head -40" % (RHARN, RBUILD, RHARN))


def gen():
    _sh("bash %s/_fixpipe_gen.sh" % RSCR, t=1800)


def build():
    _sh("rm -f %s/build.done" % RBUILD)
    _sh("setsid nohup bash %s/_fixpipe_build.sh > %s/launch.log 2>&1 & echo launched"
        % (RSCR, RBUILD))
    for _ in range(90):
        time.sleep(10)
        st = _sh("ls %s/build.done 2>/dev/null; tail -3 %s/build.log 2>/dev/null"
                 % (RBUILD, RBUILD), 120)
        if "build.done" in st:
            break
    _sh("grep -c 'error' %s/build.log; tail -30 %s/build.log; cat %s/build.tail 2>/dev/null"
        % (RBUILD, RBUILD, RBUILD))


def run(rounds=3, reps=10):
    _sh("rm -f %s/run.done" % RHARN)
    _sh("setsid nohup bash %s/_fixpipe_run.sh %d %d > %s/launch.log 2>&1 & echo launched"
        % (RSCR, rounds, reps, RHARN))
    for _ in range(60):
        time.sleep(10)
        st = _sh("ls %s/run.done 2>/dev/null; wc -l %s/run.log 2>/dev/null"
                 % (RHARN, RHARN), 120)
        if "run.done" in st:
            break
    _sh("head -40 %s/run.log; grep -E 'g\\+\\+ rc=|RESULT|cell,|FATAL|error:' %s/run.log "
        "| head -40" % (RHARN, RHARN))


def fetch():
    RESULTS.mkdir(parents=True, exist_ok=True)
    _devlab.get("%s/run.log" % RHARN, str(RESULTS / "run.log"))
    print("got run.log")


def rows():
    p = RESULTS / "run.log"
    if not p.exists():
        return {}
    out = {}
    for line in io.open(p, encoding="utf-8", errors="replace"):
        line = line.strip()
        if line.startswith("B,"):
            continue
        parts = line.split(",")
        if len(parts) == 13 and parts[0] in ("EMPTY", "M0n", "M1n", "M2e", "M0c", "M1c",
                                             "M2c", "M1n_S4", "M2e_S4", "M1n_R2k",
                                             "M1n_K64", "M1n_T32", "M1n_T16"):
            out[parts[0]] = {
                "mode": int(parts[1]), "R": int(parts[2]), "S": int(parts[3]),
                "K": int(parts[4]), "T": int(parts[5]), "cons": int(parts[6]),
                "n": int(parts[7]), "med": float(parts[8]), "p10": float(parts[9]),
                "p90": float(parts[10]), "lo": float(parts[11]), "hi": float(parts[12]),
            }
    return out


def summary():
    R = rows()
    if not R:
        print("no run.log rows -- fetch first")
        return
    print("%-9s %s" % ("cell", "med_ticks  p10  p90   n   T  K  cons"))
    for k, v in R.items():
        print("%-9s %8.0f  %6.0f %6.0f  %4d  %2d %2d  %d" %
              (k, v["med"], v["p10"], v["p90"], v["n"], v["T"], v["K"], v["cons"]))
    mc = [k for k in R if k.startswith("M") and k.endswith("c")]
    if not mc:
        print("\n[!] no consumer arm -> per protocol every reading is VOID (DCE not proven)")
    for arm, base, dst in (("M1n", "M0n", "FixPipe(L0C->GM) - Mmad only"),
                           ("M2e", "EMPTY", "pure export loop - empty"),
                           ("M2e_S4", "EMPTY", "export/4 - empty"),
                           ("M1c", "M0c", "FixPipe(c)"),
                           ("M2c", "EMPTY", "export(c) - empty")):
        if arm in R and base in R:
            d = R[arm]["med"] - R[base]["med"]
            f = R[arm]["R"] // R[arm]["S"]
            by = float(f) * R[arm]["T"] * R[arm]["T"] * 4.0
            print("\n%s - %s = %+.0f ticks over F=%d tiles = %.0f B/tile" %
                  (arm, base, d, f, by / max(f, 1)))
            if d > 0 and by > 0:
                bpt = by / d
                print("  => %.3f B/tick per core ; %.2f B/core-cycle (tick in [11,24])"
                      % (bpt, bpt / 24.0))
                print("  => aggregate 20 cores: %.2f TB/s @1.9GHz (tick=11) .. "
                      "%.2f TB/s (tick=24)"
                      % (bpt / 11.0 * 20 * 1.9e9 / 1e12,
                         bpt / 24.0 * 20 * 1.9e9 / 1e12))
    # DCE acceptance, exactly as the lead worded it
    if "M1n" in R and "M1c" in R:
        d = R["M1c"]["med"] - R["M1n"]["med"]
        print("\nDCE check: M1c - M1n = %+.0f ticks (%s)" %
              (d, "consumer costs ticks -> arm accepted" if d > 0
               else "consumer is free -> per protocol this arm is VOID"))
    if "EMPTY" in R:
        print("instrument floor (empty timed region): %.0f ticks" % R["EMPTY"]["med"])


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
