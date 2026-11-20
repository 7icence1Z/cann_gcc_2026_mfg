#!/usr/bin/env python3
"""Portable Radius T2 FP16 fixtures and raw OUTBIN comparator."""
import argparse
import hashlib
import json
from pathlib import Path
import struct

CASES = {
    "phase32_adjacent": (256, 64, (list(range(61)), list(range(80, 88))), 32),
    "phase0_three_tiles": (4100, 64, ([0, 1, 2, 2048, 4096, 4097, 4098, 4099], list(range(80, 88))), 0),
    "phase0_dense": (256, 64, (list(range(8)), list(range(80, 88))), 0),
    "phase0_large_k_empty": (256, 2052, ([], []), 0),
}

def pack(code, values):
    values = list(values)
    return struct.pack("<" + str(len(values)) + code, *values)

def fixture(name):
    n, k, selections, phase = CASES[name]
    y = ((0, 0), (100, 100))
    x = [(250, 250)] * n
    for point, slots in zip(y, selections):
        for j in slots:
            x[j] = point
    # Generic independent scan-order oracle; data are exact binary16 values
    # and all distances for the selected cases are exact binary32 integers.
    rows = ([], [])
    counts = []
    for i, (a, b) in enumerate(y):
        j = [j for j, (u, v) in enumerate(x) if (a-u)**2 + (b-v)**2 <= 0.25][:k]
        counts.append(len(j))
        rows[0].extend([i]*len(j) + [-1]*(k-len(j)))
        rows[1].extend(j + [-1]*(k-len(j)))
    blobs = {
        "x.bin": pack("e", (v for p in x for v in p)),
        "y.bin": pack("e", (v for p in y for v in p)),
        "ptr_x.bin": pack("q", (0, n)),
        "ptr_y.bin": pack("q", (0, 2)),
        "expected.bin": pack("q", rows[0]+rows[1]),
    }
    return {
        "n": n, "m": 2, "d": 2, "k": k, "r": 0.5, "ignore_same_index": False,
        "target_block_dim": 1,
        "dtype": "little-endian IEEE binary16 (x/y), little-endian int64 (ptr_x/ptr_y/out)",
        "input_shapes": {"x": [n, 2], "y": [2, 2], "ptr_x": [2], "ptr_y": [2]},
        "out_shape": [2, 2*k],
        "required_output_device_address_mod64": phase,
        "hits_per_query": counts,
        "files": {f: {"bytes": len(v), "sha256": hashlib.sha256(v).hexdigest()} for f, v in blobs.items()},
    }, blobs

def generate(dest):
    manifest = {}
    for name in CASES:
        meta, blobs = fixture(name)
        d = dest / name
        d.mkdir(parents=True, exist_ok=True)
        for key,v in blobs.items():
            (d / key).write_bytes(v)
        (d / "fixture.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
        manifest[name] = meta
    (dest / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

def compare(name, got, expected=None, limit=24):
    meta, blobs = fixture(name)
    expected = blobs["expected.bin"] if expected is None else expected
    if expected != blobs["expected.bin"]:
        print("Expected file does not match independently regenerated fixture oracle.")
        return 2
    if len(got) != len(expected):
        print(f"Wrong byte length: actual {len(got)}, expected {len(expected)}. Use the raw [2,E] payload with no guard bytes.")
        return 2
    act = struct.unpack("<"+str(len(got)//8)+"q", got)
    exp = struct.unpack("<"+str(len(expected)//8)+"q", expected)
    k = meta["k"]
    e = meta["m"] * k
    phase = meta["required_output_device_address_mod64"]
    bad = [(p, a, b) for p,(a,b) in enumerate(zip(act,exp)) if a!=b]
    for p, a, b in bad[:limit]:
        row, slot = divmod(p,e)
        q, j = divmod(slot,k)
        line, byte = divmod(phase+8*p,64)
        print(f"row={row} q={q} j={j} line={line} line_slot={byte//8}: actual={a}, oracle={b}")
    by_row = [sum(p//e==row for p,_,_ in bad) for row in (0,1)]
    physical = sorted({(phase+8*p)//64 for p,_,_ in bad})
    print(f"{name}: {'EXACT' if not bad else 'DIFF'}; scalar mismatches={len(bad)}/{len(exp)}, row0/row1={by_row}, physical lines={physical[:limit]}")
    return bool(bad)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="cmd",required=True)
    pgen=sub.add_parser("generate")
    pgen.add_argument("directory",type=Path)
    pcmp=sub.add_parser("compare")
    pcmp.add_argument("case",choices=CASES)
    pcmp.add_argument("outbin",type=Path)
    pcmp.add_argument("--expected",type=Path)
    pcmp.add_argument("--actual-phase",type=int,required=True,help="Observed device payload pointer mod 64")
    pcmp.add_argument("--limit",type=int,default=24)
    sub.add_parser("selftest")
    a=p.parse_args()
    if a.cmd=="generate":
        generate(a.directory)
        return 0
    if a.cmd=="compare":
        phase=CASES[a.case][3]
        if a.actual_phase!=phase:
            print(f"Wrong phase: reported {a.actual_phase}, required {phase}. This run is not diagnostic.")
            return 2
        return compare(a.case,a.outbin.read_bytes(),a.expected.read_bytes() if a.expected else None,a.limit)
    for name in CASES:
        _, blobs=fixture(name)
        assert compare(name,blobs["expected.bin"])==0
    good=fixture("phase32_adjacent")[1]["expected.bin"]
    bad=bytearray(good)
    struct.pack_into("<q",bad,64*8,999)
    assert compare("phase32_adjacent",bad)==1
    assert compare("phase32_adjacent",good[:-8])==2
    print("SELFTEST PASS (the DIFF and wrong-length lines above are intentional)")
    return 0

if __name__=="__main__":
    raise SystemExit(main())
