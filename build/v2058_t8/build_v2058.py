#!/usr/bin/env python3
"""Assemble ops/radius/v2058-t8-halo2d-ycast = v2056-csr-halo2d + v2054-us4-ycast (RadiusSmallDirect)."""
import hashlib
import pathlib
import shutil

ROOT = pathlib.Path(__file__).resolve().parents[2]
SRC = ROOT / "ops/radius/v2056-csr-halo2d"
DST = ROOT / "ops/radius/v2058-t8-halo2d-ycast"

if DST.exists():
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)

k2054 = (ROOT / "ops/radius/v2054-us4-ycast/op_kernel/radius.cpp").read_text(encoding="utf-8")
k2058_p = DST / "op_kernel/radius.cpp"
k2058 = k2058_p.read_text(encoding="utf-8")

S_ANC = "template <int DD, bool FP16>\n__aicore__ inline bool RadiusSmallDirect("
E_ANC = "template <int DD, bool FP16>\n__aicore__ inline bool RadiusRunSegVec("


def extract_fn(txt: str):
    i = txt.find(S_ANC)
    assert i >= 0, "start anchor not found"
    j = txt.find(E_ANC, i)
    assert j >= 0, "end anchor not found"
    return i, j, txt[i:j]


_, _, fn2054 = extract_fn(k2054)
i58, j58, fn2058 = extract_fn(k2058)
print("v2054 RadiusSmallDirect len:", len(fn2054))
print("v2056 RadiusSmallDirect len:", len(fn2058))

merged = k2058[:i58] + fn2054 + k2058[j58:]
with open(k2058_p, "w", encoding="utf-8", newline="\n") as f:
    f.write(merged)

tot = 0
for rel in [
    "op_host/radius.cpp",
    "op_kernel/radius.cpp",
    "op_kernel/radius_tiling.h",
    "op_kernel/tiling_key_radius.h",
]:
    b = (DST / rel).read_bytes()
    tot += len(b)
    crlf = b.count(b"\r\n")
    md5 = hashlib.md5(b).hexdigest()[:10]
    print("%-30s %8d B  crlf=%d  md5=%s" % (rel, len(b), crlf, md5))
print("TOTAL 4-file = %d B (limit 399360 B, margin %d B)" % (tot, 399360 - tot))
