"""Chunked upload helper for HiDevLab (local file -> remote path).

The /put endpoint rejects payloads above ~16 KB, so larger files are split
into 8000-byte parts, uploaded, then concatenated on the remote host.

usage: python -X utf8 -B build/devlab_p0_1206/put_big.py <local> <remote>
"""
import pathlib
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
CLI = [sys.executable, "-X", "utf8", "-B", str(ROOT / "build" / "devlab_cli_1206.py")]
CHUNK = 8000
TMP = ROOT / "devlab_tmp" / "parts"


def cli(*args):
    return subprocess.run(CLI + list(args), check=True, capture_output=True, text=True)


def main():
    local, remote = sys.argv[1], sys.argv[2]
    raw = pathlib.Path(local).read_bytes()
    if len(raw) <= CHUNK:
        cli("put", local, remote)
        print("UPLOADED", remote, len(raw), "single")
        return
    TMP.mkdir(parents=True, exist_ok=True)
    parts = []
    for i in range(0, len(raw), CHUNK):
        chunk = raw[i:i + CHUNK]
        p = TMP / f"chunk_{i:05d}.bin"
        p.write_bytes(chunk)
        rp = f"{remote}.p{i // CHUNK:03d}"
        cli("put", str(p), rp)
        parts.append(rp)
    cmd = "cat " + " ".join(parts) + " > " + remote + " && rm -f " + " ".join(parts)
    cli("run", cmd, "120")
    print("UPLOADED", remote, len(raw), "chunks", len(parts))


if __name__ == "__main__":
    main()
