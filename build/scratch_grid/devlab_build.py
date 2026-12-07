# -*- coding: utf-8 -*-
"""Upload ops/radius/v570-scratch-grid to the devlab box and build it there.

Only compiles. It never submits to the judge platform and never claims a timing:
a compile is a compile. Usage:  python -X utf8 -B build/scratch_grid/devlab_build.py [launch|poll]

The recipe (cmake -S .. -B .. ; cmake --build .. --target binary package) is copied
verbatim from build/_dl_build.py, which is the harness the repo already uses.
"""
import io
import pathlib
import sys
import tarfile

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "build"))
import _devlab  # noqa: E402

PKG = ROOT / "ops" / "radius" / "v570-scratch-grid"
REMOTE_TGZ = "/workspace/dsh/sg/pkg.tgz"
REMOTE_DIR = "/workspace/dsh/sg"

LAUNCH = r"""#!/bin/bash
if [ "$1" != "bg" ]; then
  mkdir -p /workspace/dsh/sg/logs
  setsid bash /workspace/dsh/sg/build.sh bg > /workspace/dsh/sg/logs/outer.log 2>&1 &
  echo LAUNCHED
  exit 0
fi
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
P=/workspace/dsh/sg/pkg
L=/workspace/dsh/sg/logs
mkdir -p $L
rm -rf $P/build
echo "===== configure ====="
cmake -S $P -B $P/build -DCANNJUDGE_COMPILE_JOBS=8 > $L/cmake.log 2>&1
echo "configure rc=$?"
tail -3 $L/cmake.log
echo "===== build ====="
cmake --build $P/build --parallel 8 --target binary package > $L/build.log 2>&1
echo "build rc=$?"
echo "----- errors -----"
grep -nE "error:|Error " $L/build.log | head -40
echo "----- tail -----"
tail -25 $L/build.log
echo "===== BUILD DONE ====="
"""

SETUP = r"""#!/bin/bash
D=/workspace/dsh/sg
mkdir -p $D/logs
cd $D
tar xzf pkg.tgz
ls pkg
setsid bash $D/build.sh bg > $D/logs/outer.log 2>&1 &
echo LAUNCHED
"""

POLL = r"""#!/bin/bash
L=/workspace/dsh/sg/logs
echo "--- running ---"; pgrep -a -f "sg/build.sh" | head -2
echo "--- outer ---"; tail -60 $L/outer.log 2>/dev/null
echo "--- END ---"
"""


def make_tgz() -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        for p in sorted(PKG.rglob("*")):
            if p.is_file():
                tf.add(str(p), arcname="pkg/" + p.relative_to(PKG).as_posix())
    return buf.getvalue()


def main(argv):
    mode = argv[0] if argv else "launch"
    if mode == "launch":
        raw = make_tgz()
        print("tgz %d B" % len(raw))
        up = _devlab.put_bytes(raw, REMOTE_TGZ)
        if "err" in up:
            print("upload failed: %s" % up["err"])
            return 1
        _devlab.put_bytes(LAUNCH.encode(), REMOTE_DIR + "/build.sh")
        _devlab.put_bytes(SETUP.encode(), REMOTE_DIR + "/setup.sh")
        _devlab.put_bytes(POLL.encode(), REMOTE_DIR + "/poll.sh")
        r = _devlab.sh("bash %s/setup.sh" % REMOTE_DIR, timeout=180)
        print("launch:", (r.get("out") or "").strip(), "rc", r.get("rc"))
        if r.get("err"):
            print(r["err"][:400])
        return 0
    r = _devlab.sh("bash %s/poll.sh" % REMOTE_DIR, timeout=120)
    print(r.get("out") or "")
    if r.get("err"):
        print(r["err"][:400])
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
