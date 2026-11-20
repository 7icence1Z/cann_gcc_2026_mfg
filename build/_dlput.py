"""Upload a harness script to the DevLab container WITHOUT running it (gzip + gunzip)."""
import gzip
import io
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import _devlab  # noqa: E402

REMOTE_DIR = "/workspace/dsh/scripts"


def main(argv):
    path = pathlib.Path(argv[0])
    text = path.read_text(encoding="utf-8")
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0) as gz:
        gz.write(text.encode("utf-8"))
    remote_gz = "%s/%s.gz" % (REMOTE_DIR, path.name)
    remote = "%s/%s" % (REMOTE_DIR, path.name)
    up = _devlab.put_bytes(buf.getvalue(), remote_gz)
    if "err" in up:
        print("upload failed: %s" % up["err"])
        return 1
    un = _devlab.sh("gunzip -f %s" % remote_gz + " && wc -c " + remote, timeout=60)
    print(un.get("out"), end="")
    if un.get("err"):
        print(un.get("err"), end="")
    return 0 if un.get("rc") == 0 else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
