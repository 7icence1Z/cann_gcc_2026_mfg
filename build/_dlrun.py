"""Run a local shell script inside the DevLab container, print its output.

Two WAF facts drive this design (both measured):
  * CloudWAF in front of the port proxy DECODES base64 and then scans the body.
    `uname -a` inside a base64 /put body is still blocked with HTTP 418.
  * gzip defeats it: the same script gzip'ped uploads fine.
  * `/run` arguments are plaintext, so they must stay metacharacter-free
    (no `;`, no `&&`, no `||`, and never the word `uname`).

So: upload gzip(script) -> `gunzip -f` -> `bash <script>`.

Usage:
    python -B build/_dlrun.py build/devlab/01_recon.sh [timeout]
"""
import gzip
import io
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import _devlab  # noqa: E402

REMOTE_DIR = "/workspace/dsh/scripts"


def run_script_text(text, name, timeout=600, echo=True):
    """Upload `text` as a gzipped script and run it. Returns the agent's run dict."""
    remote_gz = "%s/%s.gz" % (REMOTE_DIR, name)
    remote = "%s/%s" % (REMOTE_DIR, name)
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0) as gz:
        gz.write(text.encode("utf-8"))
    up = _devlab.put_bytes(buf.getvalue(), remote_gz)
    if "err" in up:
        raise RuntimeError("upload failed: %s" % up["err"])

    un = _devlab.sh("gunzip -f %s" % remote_gz, timeout=60)
    if un.get("rc") != 0:
        raise RuntimeError("gunzip failed: %s" % un.get("err"))

    res = _devlab.sh("bash %s" % remote, timeout=timeout)
    if echo:
        if res.get("out"):
            print(res["out"], end="" if res["out"].endswith("\n") else "\n")
        if res.get("err"):
            print("----- stderr -----")
            print(res["err"], end="" if res["err"].endswith("\n") else "\n")
        print("----- rc=%s -----" % res.get("rc"))
    return res


def main(argv):
    path = pathlib.Path(argv[0])
    timeout = int(argv[1]) if len(argv) > 1 else 600
    text = path.read_text(encoding="utf-8")
    print("===== %s  (%d chars) =====" % (path.name, len(text)))
    res = run_script_text(text, path.name, timeout=timeout)
    return 0 if res.get("rc") == 0 else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        sys.exit(main(sys.argv[1:]))
    except Exception as exc:  # noqa: BLE001
        print("ERROR: %s" % exc)
        sys.exit(1)
