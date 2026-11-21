import gzip
import hashlib
import io
import sys
from pathlib import Path

sys.path.insert(0, "build")
import _devlab

HERE = Path("build/devlab/idxrig")
B = "/workspace/dsh/builds/idxrig"
H = "/workspace/dsh/harness/idxrig"


def gput(local, remote):
    raw = (HERE / local).read_bytes() if not Path(local).is_absolute() else Path(local).read_bytes()
    _devlab.put_bytes(gzip.compress(raw, 9), remote + ".gz")
    r = _devlab.sh("gunzip -f " + remote + ".gz", timeout=120)
    assert r.get("rc") == 0, r
    m = _devlab.sh("md5sum " + remote, timeout=120)
    got = (m.get("out") or "").split()[0]
    want = hashlib.md5(raw).hexdigest()
    print("put", remote, "md5ok" if got == want else "MD5 MISMATCH %s != %s" % (got, want))
    return got == want


def run(cmd, t=900):
    r = _devlab.sh(cmd, timeout=t)
    return r


ok = gput("idxrig_k.cpp", B + "/files/idxrig_k.cpp")
ok = gput("driver.cpp", H + "/driver.cpp") and ok
if not ok:
    sys.exit(1)

stage = sys.argv[1] if len(sys.argv) > 1 else "all"
if stage in ("all", "build"):
    r = run("bash /workspace/dsh/scripts/_idxrig_gen.sh", 600)
    print("GEN rc=", r.get("rc"))
    print((r.get("out") or "")[-800:], (r.get("err") or "")[-1500:])
    r = run("bash /workspace/dsh/scripts/_idxrig_build.sh", 1800)
    print("BUILD:", (r.get("out") or "")[-700:])
    print((r.get("err") or "")[-2500:])
