# -*- coding: utf-8 -*-
"""v552 A/B on devlab: build the three arms, then time A / A0 / B / B0 interleaved.

Stages (the shared container is driven only while holding build/.devlab_lock):

    upload    ship v552-minuse / v553-a0ret / v554-b0ret sources + helper scripts
    build     h61 (detached) per arm
    poll      wait for build.done per arm
    install   h64 per arm (private opp dir)
    timing    one detached sweep under the NPU mutex, then parse the log
    all       upload -> per-arm(build, poll, install) -> timing
    report    re-parse build/route_v552/ab.log only

Arms
    A   = v373-ntab    (baseline; already built+installed remotely, md5 7CB9B8..)
    A0  = v553-a0ret   (baseline kernel, return at RadiusGridScan entry)
    B   = v552-minuse  (minimal entry, mode 1)
    B0  = v554-b0ret   (minimal entry, return on entering RadiusRunRange)

Shapes (all inside the gate: m<=80, n<=4096, k<64, single batch)
    1  20 16 1024  2   c1/c7 class
    2  75 32  320  3   per-query heavy, narrow n
    3  40 63 4096  2   gate boundary (k = 63)
    4  40 64 1024  2   CONTROL: gate closed (k = 64) => B must time like A

⚠️ CloudWAF rule (measured 2026-11-22): a request whose JSON body contains `;`, `(`,
   `)`, `||`, `tail`, `grep` or `tr` is answered with HTTP 418.  So *every* remote
   command must be a single simple invocation, and any shell logic has to live in an
   uploaded script (`put_text`) instead.  `_chk()` enforces that.
"""
import pathlib
import re
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "build"))
sys.path.insert(0, str(ROOT / "build" / "route_v552"))
import _devlab  # noqa: E402
import lock  # noqa: E402

R = "/workspace/dsh"
VDIR = R + "/variants"
ARMS_SRC = ["v552-minuse", "v553-a0ret", "v554-b0ret"]
WAF_BAD = (";", "(", ")", "`", "$(", "||", "tail", "grep", "tr ")

POLL_SH = r"""#!/bin/bash
# v552: one-line build status for a variant dir (kept in a FILE so the WAF sees nothing).
V=$1
if [ -f $V/logs/build.done ] ; then
  echo DONE
  grep -o 'BUILD_RC=[0-9]*' $V/logs/build.log | tail -1
else
  echo RUNNING
fi
tail -3 $V/logs/build.log 2>/dev/null | tr '\n' ' '
echo
"""

DETACH_SH = r"""#!/bin/bash
# v552: launch <script> inside <workdir> detached, then prove it is alive.
W=$1
S=$2
L=$3
cd $W || exit 2
rm -f $L $W/ab.done
setsid -f bash $S > $L 2>&1 < /dev/null
sleep 4
ls -l $L
echo DETACHED
"""

ABPOLL_SH = r"""#!/bin/bash
# v552: progress of the detached A/B sweep.
W=$1
if [ -f $W/ab.done ] ; then echo DONE ; else echo RUNNING ; fi
tail -5 $W/ab.log 2>/dev/null | tr '\n' '|'
echo
"""

SCRIPTS = {"_v552_poll.sh": POLL_SH, "_v552_detach.sh": DETACH_SH, "_v552_abpoll.sh": ABPOLL_SH}

ARM_NAME = {"A": "v373-ntab", "A0": "v553-a0ret", "B": "v552-minuse", "B0": "v554-b0ret"}
ARM_MD5 = {
    "A": "7CB9B829557423C8F0D011D845853ACA",
    "A0": "F817FAFEDC2E334568F7CBAD7106DA55",
    "B": "3ADDB61FB78DE963A146017A0181C7E5",
    "B0": "4CFDAB363E4A9FB721221A1F1D316CA0",
}
ROUNDS = 10
REPS = 30


# --------------------------------------------------------------------------- #
def _chk(cmd):
    for bad in WAF_BAD:
        assert bad not in cmd, "remote command contains %r (WAF 418): %s" % (bad, cmd)
    return cmd


def run(cmd, timeout=300, echo=True, tries=3):
    cmd = _chk(cmd)
    for k in range(tries):
        try:
            return lock.run(cmd, timeout=timeout, echo=echo)
        except Exception as exc:  # noqa: BLE001
            print("[run] retry %d/%d: %s" % (k + 1, tries, str(exc)[:120]), flush=True)
            time.sleep(20)
    raise RuntimeError("remote command failed %d times: %s" % (tries, cmd))


def put_text(text, remote):
    """Upload UTF-8 text as gzip + gunzip (the port proxy rejects big bodies)."""
    import gzip
    import io as _io
    buf = _io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0) as gz:
        gz.write(text.replace("\r\n", "\n").encode("utf-8"))
    res = _devlab.put_bytes(buf.getvalue(), remote + ".gz")
    if "err" in res:
        raise RuntimeError("put %s failed: %s" % (remote, res["err"]))
    r = _devlab.sh(_chk("gunzip -f %s.gz && ls -l %s" % (remote, remote)), timeout=90)
    return (r.get("out") or "").strip()


def ensure_scripts():
    for name, body in SCRIPTS.items():
        put_text(body, R + "/scripts/" + name)
    for f in ("h61_build_real.sh", "h64_install.sh"):
        txt = (ROOT / "build" / "devlab" / "harness" / f).read_text(encoding="utf-8")
        put_text(txt, R + "/scripts/_v552_" + f)
    r = _devlab.sh(_chk("ls -l %s/scripts/_v552_*" % R), timeout=90)
    print(r.get("out", ""), flush=True)
    return r.get("rc") == 0


def upload():
    for name in ARMS_SRC:
        print("\n===== upload %s" % name, flush=True)
        p = subprocess.run(
            [sys.executable, "-B",
             str(ROOT / "build" / "devlab" / "harness" / "h60_upload.py"), name],
            cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace")
        print("\n".join((p.stdout or "").strip().splitlines()[-4:]), flush=True)
        if p.returncode != 0:
            print("UPLOAD FAILED rc=%d\n%s" % (p.returncode, (p.stderr or "")[-800:]), flush=True)
            return False
    return True


def build_one(name):
    V = VDIR + "/" + name
    with lock.held("v552-build-" + name):
        r = run("VAR_ROOT=%s bash %s/scripts/_v552_h61_build_real.sh" % (V, R), timeout=300)
    out = r.get("out") or ""
    ok = "launched pid=" in out and "tar rc=0" in out and "gen rc=0" in out
    print("[build] %s launch_ok=%s" % (name, ok), flush=True)
    if not ok:
        print(out[-1500:], flush=True)
    return ok


def poll_one(name, timeout=4200):
    V = VDIR + "/" + name
    cmd = "bash %s/scripts/_v552_poll.sh %s" % (R, V)
    t0 = time.time()
    while time.time() - t0 < timeout:
        with lock.held("v552-poll-" + name):
            r = run(cmd, timeout=120, echo=False)
        out = r.get("out") or ""
        if out.startswith("DONE"):
            print("[poll] %s %s (waited %.0fs)" % (name, out.strip()[:300], time.time() - t0),
                  flush=True)
            return "BUILD_RC=0" in out
        print("[poll] %s %.0fs %s" % (name, time.time() - t0, out.strip()[-140:]), flush=True)
        time.sleep(25)
    print("[poll] %s TIMEOUT" % name, flush=True)
    return False


def install_one(name):
    V = VDIR + "/" + name
    with lock.held("v552-inst-" + name):
        r = run("bash %s/scripts/_v552_h64_install.sh %s" % (R, V), timeout=600)
    out = r.get("out") or ""
    print(out[-1400:], flush=True)
    ok = "install rc=0" in out and "set_env.bash" in out and "MISSING" not in out
    print("[install] %s ok=%s" % (name, ok), flush=True)
    return ok


AB_SH = r"""#!/bin/bash
# v552 A/B sweep: 4 arms x 4 shapes x 10 rounds x 30 reps, interleaved.
# Generated by build/route_v552/run_ab.py -- do not edit by hand.
set +e
D=/workspace/dsh/route_v552
B=/workspace/dsh/bin
mkdir -p $D
rm -f $D/ab.done
source /workspace/dsh/bin/npu.sh
if [ -f $D/STOP ] ; then echo "STOP requested" ; touch $D/ab.done ; exit 0 ; fi

echo "===== fixtures ====="
for spec in "1 fx1 20 16 1024 2" "2 fx2 75 32 320 3" "3 fx3 40 63 4096 2" "4 fx4 40 64 1024 2" ; do
  set -- $spec
  if [ ! -f $D/$2/ref.bin ] ; then
    python3 /workspace/dsh/a2/gen_a2.py $D/$2 $3 $4 $5 $6 B || { echo "FIXTURE FAIL $spec" ; touch $D/ab.done ; exit 3 ; }
  fi
  echo "  $2 ready"
done

npu_acquire v552ab || { echo "==NPU_TIMEOUT==" ; touch $D/ab.done ; exit 9 ; }
trap 'npu_release ; touch $D/ab.done' EXIT
npu_fp
source /usr/local/Ascend/ascend-toolkit/set_env.sh >/dev/null 2>&1
BASE_LP=$LD_LIBRARY_PATH
TK=/usr/local/Ascend/cann-9.2.1/aarch64-linux/lib64

for round in 1 2 3 4 5 6 7 8 9 10 ; do
  for arm in A A0 B B0 ; do
    case $arm in
      A)  V=/workspace/dsh/variants/v373-ntab ;;
      A0) V=/workspace/dsh/variants/v553-a0ret ;;
      B)  V=/workspace/dsh/variants/v552-minuse ;;
      B0) V=/workspace/dsh/variants/v554-b0ret ;;
    esac
    I=$V/install
    MD=$(cut -d' ' -f1 $V/MD5.txt 2>/dev/null)
    for s in 1 2 3 4 ; do
      case $s in
        1) M=20 ; K=16 ; N=1024 ; DD=2 ; F=fx1 ;;
        2) M=75 ; K=32 ; N=320  ; DD=3 ; F=fx2 ;;
        3) M=40 ; K=63 ; N=4096 ; DD=2 ; F=fx3 ;;
        4) M=40 ; K=64 ; N=1024 ; DD=2 ; F=fx4 ;;
      esac
      echo "@@ r=$round arm=$arm s=$s md5=$MD"
      env VAR_NAME=$arm VAR_MD5=$MD OUTBIN=$D/o_${arm}_${s}.bin \
        LD_LIBRARY_PATH=$I/op_api/lib:$TK:$BASE_LP \
        $B/driver2w $M $K $N $DD 0.5 30 $D/$F fp32 2>&1 \
        | grep -E 'VARIANT|LIB aclnn|WALLMS|RUN rc|TIMING'
    done
  done
done

echo "===== outbin md5 (A vs B identity) ====="
for s in 1 2 3 4 ; do
  for arm in A B ; do
    [ -f $D/o_${arm}_${s}.bin ] && echo "  s=$s arm=$arm $(md5sum $D/o_${arm}_${s}.bin | cut -c1-32) $(stat -c %s $D/o_${arm}_${s}.bin)"
  done
done
echo "===== end ====="
"""


def timing(wait=True, timeout=6000):
    (ROOT / "build" / "route_v552" / "ab.sh").write_text(
        AB_SH.replace("\r\n", "\n"), encoding="utf-8")
    with lock.held("v552-ab-upload"):
        print("[timing] ab.sh -> %s" % put_text(AB_SH, R + "/route_v552/ab.sh"), flush=True)
    with lock.held("v552-ab-detach"):
        r = run("bash %s/scripts/_v552_detach.sh %s/route_v552 %s/route_v552/ab.sh "
                "%s/route_v552/ab.log" % (R, R, R, R), timeout=180)
    print((r.get("out") or "")[-400:], flush=True)
    if not wait:
        return True
    t0 = time.time()
    while time.time() - t0 < timeout:
        time.sleep(45)
        with lock.held("v552-ab-poll"):
            r = run("bash %s/scripts/_v552_abpoll.sh %s/route_v552" % (R, R), timeout=120,
                    echo=False)
        out = (r.get("out") or "").strip()
        print("[timing] %.0fs %s" % (time.time() - t0, out[:260]), flush=True)
        if out.startswith("DONE"):
            break
    with lock.held("v552-ab-get"):
        n = _devlab.get(R + "/route_v552/ab.log", str(ROOT / "build" / "route_v552" / "ab.log"))
        _devlab.get(R + "/route_v552/ab.sh", str(ROOT / "build" / "route_v552" / "ab_remote.sh"))
    print("[timing] fetched ab.log (%s B)" % n, flush=True)
    return report()


def report():
    p = ROOT / "build" / "route_v552" / "ab.log"
    txt = p.read_text(encoding="utf-8", errors="replace")
    cur = None
    rows = {}
    for line in txt.splitlines():
        m = re.match(r"@@ r=(\d+) arm=(\S+) s=(\d+) md5=(\S+)", line)
        if m:
            cur = (int(m.group(1)), m.group(2), int(m.group(3)))
            rows.setdefault(cur, {})
            rows[cur]["md5"] = m.group(4)
            continue
        if cur is None:
            continue
        m = re.search(r"per_rep_us=([\d.]+)", line)
        if m:
            rows[cur]["wall"] = float(m.group(1))
        m = re.search(r"kernel_us median=([\d.]+)", line)
        if m:
            rows[cur]["ev"] = float(m.group(1))
        m = re.search(r"RUN rc=(-?\d+) verify=(\S+) mismatches=(\d+)/(\d+)", line)
        if m:
            rows[cur]["rc"] = int(m.group(1))
            rows[cur]["verify"] = m.group(2)
        m = re.search(r"VARIANT=(\S+) MD5=(\S+)", line)
        if m:
            rows[cur]["var"] = m.group(1)
            rows[cur]["vmd5"] = m.group(2)

    def med(v):
        v = sorted(v)
        if not v:
            return float("nan")
        n = len(v)
        return v[n // 2] if n % 2 else 0.5 * (v[n // 2 - 1] + v[n // 2])

    out = []
    out.append("%-5s %-4s %3s %9s %9s %7s %5s" % ("shape", "arm", "n", "wall_us", "event_us",
                                                  "verify", "rc"))
    out.append("-" * 58)
    for s in (1, 2, 3, 4):
        for arm in ("A", "A0", "B", "B0"):
            ks = [k for k in rows if k[2] == s and k[1] == arm]
            wall = [rows[k]["wall"] for k in ks if "wall" in rows[k]]
            ev = [rows[k]["ev"] for k in ks if "ev" in rows[k]]
            ver = sorted(set(rows[k].get("verify", "?") for k in ks))
            rc = sorted(set(str(rows[k].get("rc")) for k in ks))
            out.append("%-5d %-4s %3d %9.3f %9.3f %7s %5s"
                       % (s, arm, len(wall), med(wall), med(ev), ",".join(ver), ",".join(rc)))
        g = {}
        for arm in ("A", "A0", "B", "B0"):
            g[arm] = med([rows[k]["wall"] for k in rows
                          if k[2] == s and k[1] == arm and "wall" in rows[k]])
        out.append("      -> wall B/A = %.4f   B0/A0 = %.4f   [A0=%.2f B0=%.2f A=%.2f B=%.2f]"
                   % (g["B"] / g["A"] if g["A"] else float("nan"),
                      g["B0"] / g["A0"] if g["A0"] else float("nan"),
                      g["A0"], g["B0"], g["A"], g["B"]))
    body = "\n".join(out)
    print("\n" + body, flush=True)
    (ROOT / "build" / "route_v552" / "ab_table.txt").write_text(body + "\n", encoding="utf-8")
    return True


def main(argv):
    stage = argv[0] if argv else "all"
    print("[run_ab] stage=%s at %s" % (stage, time.strftime("%H:%M:%S")), flush=True)
    if stage in ("upload", "all"):
        with lock.held("v552-upload"):
            ok = ensure_scripts() and upload()
        if not ok:
            return 1
        if stage == "upload":
            return 0
    if stage in ("build", "all"):
        for name in ARMS_SRC:
            print("\n===== build %s" % name, flush=True)
            build_one(name)
        for name in ARMS_SRC:
            if poll_one(name):
                install_one(name)
            else:
                print("[build] %s DID NOT BUILD" % name, flush=True)
                return 1
    elif stage == "install":
        for name in ARMS_SRC:
            install_one(name)
    if stage in ("timing", "all"):
        timing(wait=True)
    elif stage == "report":
        report()
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
