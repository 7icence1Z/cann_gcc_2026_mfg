"""WR stage — ship the diagnostic twin to the DevLab container and run it.

Two hard transport facts:
  * `/run` arguments must be metacharacter-free  -> every shell body is uploaded
    and merely invoked as `bash <path>`.
  * a single `/put` body is capped ~20 KB (base64 inflates 1.33x) -> files are
    split into <=10000 B chunks and reassembled remotely.

Usage:
    python -B build/devlab/wr/wr_stage.py up
    python -B build/devlab/wr/wr_stage.py build
    python -B build/devlab/wr/wr_stage.py poll
    python -B build/devlab/wr/wr_stage.py run [reps] [dmask]
    python -B build/devlab/wr/wr_stage.py sh "<cmd>" [timeout]
"""
import gzip
import hashlib
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "build"))
import _devlab  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
PKG = HERE / "_pkg"
DRV = HERE / "driver.cpp"
REM = "/workspace/dsh/wr"
UPDIR = REM + "/up"
CHUNK = 10000

FILES = [
    ("CMakeLists.txt", PKG / "CMakeLists.txt"),
    ("op_host/CMakeLists.txt", PKG / "op_host/CMakeLists.txt"),
    ("op_host/radius.cpp", PKG / "op_host/radius.cpp"),
    ("op_kernel/CMakeLists.txt", PKG / "op_kernel/CMakeLists.txt"),
    ("op_kernel/radius.cpp", PKG / "op_kernel/radius.cpp"),
    ("op_kernel/radius_tiling.h", PKG / "op_kernel/radius_tiling.h"),
    ("op_kernel/tiling_key_radius.h", PKG / "op_kernel/tiling_key_radius.h"),
    ("harness_driver.cpp", DRV),
]

BOOT_SH = r"""#!/bin/bash
set +e
R=/workspace/dsh/wr
P=$R/diag/proj
H=$R/diag/harness
L=$R/logs
mkdir -p $P/op_host $P/op_kernel $H $L
for rel in CMakeLists.txt op_host/CMakeLists.txt op_host/radius.cpp \
           op_kernel/CMakeLists.txt op_kernel/radius.cpp \
           op_kernel/radius_tiling.h op_kernel/tiling_key_radius.h \
           harness_driver.cpp ; do
  key=$(echo $rel | tr '/' '_')
  out=$P/$rel
  case $rel in harness_driver.cpp) out=$H/driver.cpp ;; esac
  cat $R/up/$key.p* > $out 2>/dev/null
  printf '%-34s %7d B  %s\n' "$rel" "$(stat -c %s $out)" "$(md5sum $out | cut -d' ' -f1)"
done
echo "=== expected ==="
cat $R/up/expected.txt
echo "=== END BOOT ==="
"""

BUILD_SH = r"""#!/bin/bash
if [ "$1" != "bg" ]; then
  setsid bash /workspace/dsh/wr/build.sh bg > /workspace/dsh/wr/logs/outer.log 2>&1 &
  echo LAUNCHED
  exit 0
fi
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
P=/workspace/dsh/wr/diag/proj
L=/workspace/dsh/wr/logs
rm -rf $P/build
echo "=== cmake configure ==="
cmake -S $P -B $P/build -DCANNJUDGE_COMPILE_JOBS=8 > $L/cmake.log 2>&1
echo "configure rc=$?"
tail -4 $L/cmake.log
echo "=== build ==="
cmake --build $P/build --parallel 8 --target binary package > $L/build.log 2>&1
echo "build rc=$?"
grep -nE 'error:' $L/build.log | head -20
tail -6 $L/build.log
echo "=== package ==="
RUN=$(ls $P/build_out/*.run $P/build/*.run 2>/dev/null | head -1)
echo "RUN=$RUN"
bash $RUN --quiet --nox11 --install-path=/workspace/dsh/wr/diag/install > $L/install.log 2>&1
echo "install rc=$?"
ls $L/../../diag/install/vendors/custom/op_api/lib 2>/dev/null
ls /workspace/dsh/wr/diag/install/vendors/custom/op_api/include 2>/dev/null
echo "=== BUILD DONE ==="
"""

RUN_SH = r"""#!/bin/bash
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
I=/workspace/dsh/wr/diag/install/vendors/custom
H=/workspace/dsh/wr/diag/harness
REPS=${1:-30}
DMASK=${2:-15}
MD5=$(md5sum /workspace/dsh/wr/diag/proj/op_kernel/radius.cpp | cut -d' ' -f1)
echo "kernel md5 = $MD5"
g++ -O2 -std=c++17 -ffp-contract=off $H/driver.cpp -o $H/driver \
    -I$AH/include -I$I/op_api/include \
    -L$I/op_api/lib -L$AH/lib64 \
    -lcust_opapi -lnnopbase -lascendcl \
    -Wl,-rpath,$I/op_api/lib -Wl,-rpath,$AH/lib64 2>&1 | head -20
echo "g++ bin=$(stat -c %s $H/driver 2>/dev/null || echo NONE) B"
LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH \
ASCEND_CUSTOM_OPP_PATH=$I:$ASCEND_CUSTOM_OPP_PATH \
    timeout 900 $H/driver wr-diag "$MD5" $REPS $DMASK
echo "----- driver rc=$? -----"
"""

STATUS_SH = r"""#!/bin/bash
L=/workspace/dsh/wr/logs
echo "--- procs ---"
pgrep -a -f 'build.sh bg' | head -3
echo "--- outer ---"
tail -4 $L/outer.log 2>/dev/null
echo "--- build ---"
tail -10 $L/build.log 2>/dev/null
echo "--- install ---"
tail -4 $L/install.log 2>/dev/null
"""


def b64len(raw):
    return (len(raw) + 2) // 3 * 4


def upload_file(rel, path):
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    key = rel.replace("/", "_")
    n = 0
    for off in range(0, len(raw), CHUNK):
        part = raw[off:off + CHUNK]
        name = "%s/%s.p%03d" % (UPDIR, key, n)
        r = _devlab.put_bytes(part, name)
        if "err" in r:
            raise RuntimeError("put %s failed: %s" % (name, r["err"]))
        n += 1
    print("  %-34s %7d B -> %d chunk(s)  md5=%s" % (rel, len(raw), n,
                                                    hashlib.md5(raw).hexdigest()))
    return hashlib.md5(raw).hexdigest()


def main(argv):
    op = argv[0] if argv else "up"
    if op == "up":
        print("expected md5:")
        exp = []
        for rel, path in FILES:
            md5 = upload_file(rel, path)
            exp.append("%s %s" % (md5, rel))
        _devlab.sh("mkdir -p %s %s/diag %s/logs" % (UPDIR, REM, REM))
        _devlab.put_bytes(("\n".join(exp) + "\n").encode(), UPDIR + "/expected.txt")
        # shell bodies carry metacharacters -> upload gzipped, gunzip remotely
        for name, body in (("boot.sh", BOOT_SH), ("build.sh", BUILD_SH),
                           ("run.sh", RUN_SH), ("status.sh", STATUS_SH)):
            gz = gzip.compress(body.encode("utf-8"), 9)
            _devlab.put_bytes(gz, "%s/%s.gz" % (REM, name))
            _devlab.sh("gunzip -f %s/%s.gz" % (REM, name), timeout=60)
        r = _devlab.sh("bash /workspace/dsh/wr/boot.sh", timeout=120)
        print(r.get("out", "").strip())
        if r.get("err"):
            print("--stderr--", r["err"][:300])
    elif op == "build":
        r = _devlab.sh("bash /workspace/dsh/wr/build.sh", timeout=120)
        print(r.get("out", "").strip(), r.get("err", "")[:300])
    elif op == "poll":
        r = _devlab.sh("bash /workspace/dsh/wr/status.sh", timeout=60)
        print(r.get("out", "").strip())
    elif op == "run":
        reps = argv[1] if len(argv) > 1 else "30"
        dmask = argv[2] if len(argv) > 2 else "15"
        r = _devlab.sh("bash /workspace/dsh/wr/run.sh %s %s" % (reps, dmask), timeout=900)
        print(r.get("out", "").strip())
        if r.get("err"):
            print("--stderr--", r["err"][:500])
        print("rc=%s" % r.get("rc"))
    elif op == "sh":
        r = _devlab.sh(argv[1], timeout=int(argv[2]) if len(argv) > 2 else 120)
        print(r.get("out", "").strip())
        if r.get("err"):
            print("--stderr--", r["err"][:500])
        print("rc=%s" % r.get("rc"))
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
