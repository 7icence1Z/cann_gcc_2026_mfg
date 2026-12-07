# -*- coding: utf-8 -*-
"""只推指定夹具目录，**长退避**（网关对连续上传会回 HTTP 500/403，短重试无效）。"""
import gzip
import hashlib
import io
import sys
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "build"))
import _devlab  # noqa: E402

RD = "/workspace/dsh/route_bd/fx"
LOCAL = ROOT / "build" / "route_bd" / "fx"


def push(local: Path, remote: str, tries: int = 10) -> bool:
    raw = local.read_bytes()
    md5 = hashlib.md5(raw).hexdigest().upper()
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0) as gz:
        gz.write(raw)
    blob = buf.getvalue()
    for k in range(tries):
        _devlab.sh("rm -f %s.p* %s.gz >/dev/null 2>&1" % (remote, remote))
        try:
            _devlab.put_bytes(blob, remote + ".gz")
            r = _devlab.sh("gzip -df %s.gz && md5sum %s | cut -d' ' -f1" % (remote, remote))
        except Exception as exc:  # noqa: BLE001
            print("  try%d 异常 %s: %s" % (k + 1, local.name, str(exc)[:60]), flush=True)
            time.sleep(8 + 4 * k)
            continue
        got = (r.get("out") or "").strip().upper()
        if got == md5:
            return True
        print("  try%d md5 不符 %s 远端=%s" % (k + 1, local.name, got[:10]), flush=True)
        time.sleep(8 + 4 * k)
    return False


def main(argv):
    names = argv[1:] or ["c1n2k_fp32", "c2n2k_fp32"]
    ok = True
    for name in names:
        d = LOCAL / name
        _devlab.sh("mkdir -p %s/%s" % (RD, name))
        for f in sorted(p for p in d.iterdir() if p.is_file()):
            good = push(f, "%s/%s/%s" % (RD, name, f.name))
            print("%s/%s %s" % (name, f.name, "ok" if good else "FAIL"), flush=True)
            ok = ok and good
            time.sleep(1.5)
    print("ALL_OK=%s" % ok, flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
