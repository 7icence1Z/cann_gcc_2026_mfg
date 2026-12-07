# -*- coding: utf-8 -*-
"""Build ops/radius/v2084-c4c5-batch from the clean baseline ops/radius/v2072-t11-combo.

Byte-copy (no newline translation), then verify md5 + CRLF == 0.
"""
import hashlib
import pathlib
import shutil
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
SRC = ROOT / "ops" / "radius" / "v2072-t11-combo"
DST = ROOT / "ops" / "radius" / "v2084-c4c5-batch"

FILES = [
    "NOTES.md",
    "op_host/radius.cpp",
    "op_kernel/radius.cpp",
    "op_kernel/radius_tiling.h",
    "op_kernel/tiling_key_radius.h",
]


def main() -> int:
    if DST.exists():
        print("ERR: %s already exists" % DST)
        return 2
    DST.mkdir(parents=True)
    for rel in FILES:
        s = SRC / rel
        d = DST / rel
        d.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(s, d)          # binary copy: no newline translation
        raw = d.read_bytes()
        crlf = raw.count(b"\r\n")
        ok = hashlib.md5(raw).hexdigest() == hashlib.md5(s.read_bytes()).hexdigest()
        print("%-28s %7d B  md5=%s  CRLF=%d  identical=%s"
              % (rel, len(raw), hashlib.md5(raw).hexdigest()[:12], crlf, ok))
        if not ok or crlf != 0:
            print("ERR: copy not clean")
            return 3
    tot = sum((DST / f).stat().st_size for f in FILES)
    print("total 4 source files = %d B" % (tot - (DST / "NOTES.md").stat().st_size))
    return 0


if __name__ == "__main__":
    sys.exit(main())
