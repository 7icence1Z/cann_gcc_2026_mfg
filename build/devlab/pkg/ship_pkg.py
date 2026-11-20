"""Pack build/devlab/pkg/<name> into /workspace/dsh/variants/<name>/pkg.tar.gz (binary upload).

_dlput.py only ships UTF-8 text (it re-encodes), so the tarball goes through put_bytes.
The remote build script does `tar xzf pkg.tar.gz -C src` and then expects src/op_kernel/*,
src/op_host/* -- so the archive holds the four submitted files at those relative paths.
"""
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


def main(argv):
    name = argv[0] if argv else "v378-s2ub"
    src = pathlib.Path("build/devlab/pkg") / name
    assert (src / "op_kernel/radius.cpp").is_file(), src
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w") as tf:
        for rel in FILES:
            data = (src / rel).read_bytes().replace(b"\r\n", b"\n")
            ti = tarfile.TarInfo("./" + rel)
            ti.size = len(data)
            ti.mtime = 0
            ti.mode = 0o644
            tf.addfile(ti, io.BytesIO(data))
    payload = gzip.compress(raw.getvalue(), mtime=0)
    remote = "/workspace/dsh/variants/%s/pkg.tar.gz" % name
    _devlab.sh("mkdir -p /workspace/dsh/variants/%s" % name, timeout=30)
    up = _devlab.put_bytes(payload, remote)
    if "err" in up:
        print("upload failed: %s" % up["err"])
        return 1
    print("local  tar=%d B gz=%d B md5=%s" % (len(raw.getvalue()), len(payload),
                                              hashlib.md5(payload).hexdigest()[:12]))
    out = _devlab.sh("ls -l %s && md5sum %s" % (remote, remote), timeout=30)
    print((out.get("out") or "") + (out.get("err") or ""), end="")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
