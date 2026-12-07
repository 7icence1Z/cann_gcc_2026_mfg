"""Root measurement helper: bytes / md5 / crc32 / CRLF / lines for an op package kernel.

Usage:  python -B build/cb01/root/_meas.py ops/radius/v1231-idrow
Prints a single TSV-ish line. No quoting games: run it as a file.
"""
import hashlib
import os
import sys
import zlib

BAD = []


def measure(pkg, kern="op_kernel/radius.cpp"):
    p = os.path.join(pkg.replace("\\", "/"), kern)
    if not os.path.exists(p):
        return None
    b = open(p, "rb").read()
    return {
        "path": p.replace("\\", "/"),
        "bytes": len(b),
        "md5": hashlib.md5(b).hexdigest().upper(),
        "crc32": format(zlib.crc32(b) & 0xFFFFFFFF, "08X"),
        "crlf": b.count(b"\r\n"),
        "lines": b.count(b"\n") + (0 if b.endswith(b"\n") else 1),
        "alt": b.count("\x0b".encode()) + b.count("\x08".encode()),
    }


def show(pkg):
    m = measure(pkg)
    if m is None:
        print("MISSING %s" % pkg)
        return None
    print("%-22s bytes=%-7d lines=%-5d CRLF=%-3d md5=%s crc32=%s ctrl=%d"
          % (os.path.basename(pkg.rstrip("/\\")), m["bytes"], m["lines"],
             m["crlf"], m["md5"], m["crc32"], m["alt"]))
    if m["alt"]:
        BAD.append(m["path"])
    return m


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    rows = []
    for pkg in sys.argv[1:]:
        m = show(pkg)
        if m:
            rows.append(m)
    if len(rows) == 2:
        d = rows[1]["bytes"] - rows[0]["bytes"]
        print("DELTA bytes = %+d   (A=%s  B=%s)" % (d, rows[0]["md5"][:8], rows[1]["md5"][:8]))
        print("MD5 identical: %s" % (rows[0]["md5"] == rows[1]["md5"]))
    if BAD:
        print("!! CONTROL CHARS IN: %s" % BAD)
        return 1
    print("RESULT: OK (no control chars)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
