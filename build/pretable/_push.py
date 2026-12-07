"""Chunked upload for the DevLab agent (single /put body is capped / flaky).

usage: python -B build/pretable/_push.py <local> <remote>
Splits into 6000-byte pieces, PUTs each to <remote>.partNNN with retries, then
`cat`s them back together on the remote side.
"""
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import _devlab  # noqa: E402

CHUNK = 6000


def put_retry(raw, remote, tries=6):
    last = None
    for k in range(tries):
        try:
            return _devlab.put_bytes(raw, remote)
        except Exception as exc:  # noqa: BLE001
            last = exc
            time.sleep(1.5 + 2.0 * k)
    raise RuntimeError("put failed after %d tries: %s" % (tries, str(last)[:200]))


def main(argv):
    local, remote = argv[0], argv[1]
    raw = pathlib.Path(local).read_bytes()
    n = (len(raw) + CHUNK - 1) // CHUNK
    parts = []
    for i in range(n):
        piece = raw[i * CHUNK:(i + 1) * CHUNK]
        p = "%s.part%03d" % (remote, i)
        put_retry(piece, p)
        parts.append(p)
        print("  %d/%d" % (i + 1, n), flush=True)
    res = _devlab.sh("cat %s > %s.tmp" % (" ".join(parts), remote), timeout=180)
    if res.get("rc") != 0:
        raise RuntimeError("concat failed: %s %s" % (res.get("out"), res.get("err")))
    _devlab.sh("rm -f %s" % " ".join(parts), timeout=120)
    res = _devlab.sh("mv %s.tmp %s" % (remote, remote), timeout=120)
    out = _devlab.sh("stat -c %s %s" % (remote,), timeout=120)
    print("pushed %d B in %d chunks -> %s  remote=%s" % (len(raw), n, remote, out.get("out", "").strip()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
