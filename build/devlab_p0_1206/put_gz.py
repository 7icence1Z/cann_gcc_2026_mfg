"""Upload a local file gzip-compressed, then decompress it on the remote host.

usage: python -X utf8 -B build/devlab_p0_1206/put_gz.py <local> <remote>
"""
import gzip
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
CLI = [sys.executable, "-X", "utf8", "-B", str(ROOT / "build" / "devlab_cli_1206.py")]
TMP = ROOT / "devlab_tmp"


def cli(*args):
    return subprocess.run(CLI + list(args), check=True, capture_output=True, text=True)


def main():
    local, remote = sys.argv[1], sys.argv[2]
    raw = pathlib.Path(local).read_bytes()
    TMP.mkdir(parents=True, exist_ok=True)
    gz = TMP / (pathlib.Path(remote).name + ".gz")
    gz.write_bytes(gzip.compress(raw, 9))
    rp = remote + ".gz"
    cli("put", str(gz), rp)
    cli("run", "gzip -df " + rp, "60")
    print("UPLOAD_GZ", remote, len(raw), "->", gz.stat().st_size)


if __name__ == "__main__":
    main()
