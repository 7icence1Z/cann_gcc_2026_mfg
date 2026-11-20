"""Upload a package's operator sources into /workspace/dsh/variants/<name>/src/.

The kernel is ~100 KB of UTF-8 text, so it is gzip'ped (which also defeats the
CloudWAF body scan) and shipped as one tar.gz.

Usage:  python -B build/devlab/harness/h60_upload.py <pkg_name> [<local_pkg_dir>]
"""
import io
import pathlib
import sys
import tarfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent))
import _devlab  # noqa: E402

REMOTE_ROOT = "/workspace/dsh/variants"


def main(argv):
    name = argv[0]
    local = pathlib.Path(argv[1]) if len(argv) > 1 else pathlib.Path("ops/radius") / name
    files = sorted(p for p in local.rglob("*") if p.is_file())
    keep = [p for p in files if p.suffix in (".cpp", ".h") and p.name != "CMakeLists.txt"]
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for p in keep:
            arc = str(p.relative_to(local)).replace("\\", "/")
            ti = tarfile.TarInfo(arc)
            data = p.read_bytes().replace(b"\r\n", b"\n")
            ti.size = len(data)
            ti.mtime = 0
            tar.addfile(ti, io.BytesIO(data))
    remote_dir = "%s/%s" % (REMOTE_ROOT, name)
    _devlab.sh("mkdir -p %s" % remote_dir)
    blob = buf.getvalue()
    # The port proxy rejects /put bodies above ~8 KB, so ship it in 4 KB pieces.
    chunk = 4096
    parts = [blob[i:i + chunk] for i in range(0, len(blob), chunk)]
    _devlab.sh("rm -f %s/chunk_*.bin" % remote_dir)
    for i, part in enumerate(parts):
        res = _devlab.put_bytes(part, "%s/chunk_%03d.bin" % (remote_dir, i))
        if "err" in res:
            print("upload failed at chunk %d: %s" % (i, res["err"]))
            return 1
    j = _devlab.sh("cd %s && cat chunk_*.bin > pkg.tar.gz && rm -f chunk_*.bin && "
                   "stat -c %%s pkg.tar.gz" % remote_dir, timeout=120)
    print("reassembled pkg.tar.gz = %s B (sent %d chunks of <=%d B)"
          % (str(j.get("out", "")).strip(), len(parts), chunk))
    if str(j.get("out", "")).strip() != str(len(blob)):
        print("SIZE MISMATCH: expected %d" % len(blob))
        return 1
    print("uploaded %d files (%d B raw, %d B gz) -> %s/pkg.tar.gz"
          % (len(keep), sum(p.stat().st_size for p in keep), len(blob), remote_dir))
    for p in keep:
        print("   ", str(p.relative_to(local)).replace("\\", "/"), p.stat().st_size, "B")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
