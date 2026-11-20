"""Chunked binary upload of a package tarball (the /put proxy rejects ~20 KB bodies).

Splits the gzip'd tarball into <=CHUNK base64 parts, PUTs each to the scripts dir (the only
path the proxy accepts), then assembles + verifies remotely:
    cat p0 p1 ... | base64 -d > variants/<name>/pkg.tar.gz
"""
import base64
import gzip
import hashlib
import io
import pathlib
import sys
import tarfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent))
import _devlab  # noqa: E402

FILES = ["op_kernel/radius.cpp", "op_kernel/radius_tiling.h",
         "op_kernel/tiling_key_radius.h", "op_host/radius.cpp"]
CHUNK = 5500          # base64 chars per part (keeps the JSON body under the proxy limit)


def tarball(name):
    src = pathlib.Path("build/devlab/pkg") / name
    assert (src / "op_kernel/radius.cpp").is_file(), src
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w") as tf:
        for rel in FILES:
            data = (src / rel).read_bytes().replace(b"\r\n", b"\n")
            ti = tarfile.TarInfo("./" + rel)
            ti.size, ti.mtime, ti.mode = len(data), 0, 0o644
            tf.addfile(ti, io.BytesIO(data))
    return gzip.compress(raw.getvalue(), mtime=0)


def main(argv):
    name = argv[0] if argv else "v378-s2ub"
    payload = tarball(name)
    b64 = base64.b64encode(payload).decode()
    parts = [b64[i:i + CHUNK] for i in range(0, len(b64), CHUNK)]
    print("tarball %d B  gz %d B  b64 %d  parts %d" % (0, len(payload), len(b64), len(parts)))
    names = []
    for i, part in enumerate(parts):
        rn = "/workspace/dsh/scripts/%s.b64.p%02d" % (name, i)
        up = _devlab.put_bytes(part.encode(), rn)
        if "err" in up:
            raise SystemExit("part %d upload failed: %s" % (i, up["err"]))
        names.append("%s.b64.p%02d" % (name, i))
    cmd = ("cd /workspace/dsh/scripts && cat %s | base64 -d > /tmp/%s.tar.gz && "
           "mkdir -p /workspace/dsh/variants/%s && cp /tmp/%s.tar.gz /workspace/dsh/variants/%s/pkg.tar.gz && "
           "rm -f %s && ls -l /workspace/dsh/variants/%s/pkg.tar.gz && md5sum /workspace/dsh/variants/%s/pkg.tar.gz"
           % (" ".join(names), name, name, name, name, " ".join(names), name, name))
    out = _devlab.sh(cmd, timeout=90)
    print("local md5 = %s" % hashlib.md5(payload).hexdigest())
    print((out.get("out") or "") + (out.get("err") or ""), end="")
    return 0 if out.get("rc") == 0 else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
