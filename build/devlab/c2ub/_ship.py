"""ship: gzip a local file, put the .gz, gunzip + md5-verify remotely."""
import gzip
import hashlib
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "build"))
import _devlab  # noqa: E402


def ship(local, remote):
    raw = pathlib.Path(local).read_bytes()
    gz = str(local) + ".gz"
    with gzip.GzipFile(filename="", mode="wb", fileobj=open(gz, "wb"), mtime=0) as f:
        f.write(raw)
    for i in range(0, pathlib.Path(gz).stat().st_size, 12000):
        pass
    _devlab.put(gz, remote + ".gz")
    r1 = _devlab.sh("gunzip -f %s.gz" % remote, timeout=120)
    r2 = _devlab.sh("md5sum %s" % remote, timeout=120)
    want = hashlib.md5(raw).hexdigest()
    got = (r2.get("out") or "").strip()
    print("put %-24s %6d B  %s" % (pathlib.Path(local).name, len(raw),
                                   "OK" if want in got else "MISMATCH (%s vs %s)" % (want, got)))
    pathlib.Path(gz).unlink()
    return want in got


if __name__ == "__main__":
    ok = ship(sys.argv[1], sys.argv[2])
    sys.exit(0 if ok else 1)
