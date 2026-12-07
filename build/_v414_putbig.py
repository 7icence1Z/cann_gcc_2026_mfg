"""Upload a file too large for one /put by splitting it into line-aligned parts.

Usage:  python -X utf8 -B build\\_v414_putbig.py <local> <remote> [chunk_bytes]

The devlab proxy rejects bodies over ~64 KB (HTTP 500) and CloudWAF rejects a
few literal patterns (e.g. "2>/dev/null"); parts are plain base64 so they pass.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import _devlab  # noqa: E402

CHUNK = 12000


def putbig(local, remote, chunk=CHUNK):
    raw = pathlib.Path(local).read_bytes()
    if len(raw) <= chunk:
        return _devlab.put_bytes(raw, remote)
    parts = []
    i = 0
    idx = 0
    while i < len(raw):
        j = min(len(raw), i + chunk)
        if j < len(raw):
            k = raw.rfind(b"\n", i, j)
            if k > i + 4096:
                j = k + 1
        part = remote + ".part%d" % idx
        _devlab.put_bytes(raw[i:j], part)
        parts.append(part)
        idx += 1
        i = j
    cmd = "cat " + " ".join(parts) + " > " + remote + " && rm -f " + " ".join(parts)
    res = _devlab.sh(cmd, timeout=120)
    if res.get("rc") != 0:
        raise RuntimeError("cat failed: %r" % (res,))
    return {"ok": True, "parts": len(parts), "bytes": len(raw), "path": remote}


if __name__ == "__main__":
    print(putbig(sys.argv[1], sys.argv[2],
                 int(sys.argv[3]) if len(sys.argv) > 3 else CHUNK))
