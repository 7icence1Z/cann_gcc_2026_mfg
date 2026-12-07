# -*- coding: utf-8 -*-
"""v2202 analysis: confirm cidfold source, hunk inventory, orthogonality, banned primitives.
READ-ONLY except for printing. No git, no edits to existing packages.
"""
import difflib, hashlib, pathlib, re, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
OP = ROOT / "ops" / "radius"

def rd(p):
    b = p.read_bytes()
    return b.decode("utf-8")

def md5(b):
    return hashlib.md5(b).hexdigest()

FILES = ["op_host/radius.cpp", "op_kernel/radius.cpp",
         "op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h"]

pkgs = ["v2136-c2-thin-unlock", "v2174-add-i32-cid", "v2177-s5-tail3del",
        "v2188-c3-bulkarm", "v2192-ms-tail3del"]
print("=== file md5 / size / lines ===")
for p in pkgs:
    tot = 0
    for f in FILES:
        b = (OP / p / f).read_bytes()
        tot += len(b)
        print(f"{p:24s} {f:32s} {len(b):8d}  {md5(b)}")
    print(f"{p:24s} {'TOTAL':32s} {tot:8d}")
    print()

def hunks(base_p, new_p):
    a = rd(OP / base_p / "op_kernel/radius.cpp").splitlines(keepends=True)
    b = rd(OP / new_p / "op_kernel/radius.cpp").splitlines(keepends=True)
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    out = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        out.append((tag, i1 + 1, i2, j1 + 1, j2, i2 - i1, j2 - j1))
    return out, a, b

print("=== hunks: v2136 -> v2174 (cidfold source) ===")
h74, a74, b74 = hunks("v2136-c2-thin-unlock", "v2174-add-i32-cid")
for h in h74:
    print(f"  {h[0]:8s} base L{h[1]}-{h[2]} -> new L{h[3]}-{h[4]}  (-{h[5]}/+{h[6]})")
print(f"  TOTAL {len(h74)} hunks")

print("\n=== hunks: v2136 -> v2188 ===")
h88, _, _ = hunks("v2136-c2-thin-unlock", "v2188-c3-bulkarm")
for h in h88:
    print(f"  {h[0]:8s} base L{h[1]}-{h[2]} -> new L{h[3]}-{h[4]}  (-{h[5]}/+{h[6]})")

print("\n=== hunks: v2136 -> v2177 ===")
h77, _, _ = hunks("v2136-c2-thin-unlock", "v2177-s5-tail3del")
for h in h77:
    print(f"  {h[0]:8s} base L{h[1]}-{h[2]} -> new L{h[3]}-{h[4]}  (-{h[5]}/+{h[6]})")

print("\n=== hunks: v2136 -> v2192 ===")
h92, _, _ = hunks("v2136-c2-thin-unlock", "v2192-ms-tail3del")
for h in h92:
    print(f"  {h[0]:8s} base L{h[1]}-{h[2]} -> new L{h[3]}-{h[4]}  (-{h[5]}/+{h[6]})")

# orthogonality: old ranges of v2174 vs old ranges of v2188/v2177 and v2192
def overlap(r1, r2):
    return not (r1[1] <= r2[0] or r2[1] <= r1[0])
print("\n=== pairwise old-range overlap (base coordinates) ===")
for name, hs in [("v2174", h74), ("v2188", h88), ("v2177", h77), ("v2192", h92)]:
    for h in hs:
        pass
for i, h in enumerate(h74):
    for nm, hs in [("v2188", h88), ("v2177", h77)]:
        for g in hs:
            if overlap((h[1], h[2]), (g[1], g[2])):
                print(f"  OVERLAP v2174 #{i} L{h[1]}-{h[2]} vs {nm} L{g[1]}-{g[2]}")
print("  (no output above = no overlap)")

# banned primitive scan over ADDED lines only
BANNED = [r"Muls\s*<\s*int32", r"Select\s*\(", r"Duplicate\s*<\s*int64",
          r"And\s*<\s*uint8", r"And\s*<\s*int32", r"Or\s*<\s*uint16",
          r"RoundMode::CAST_FLOOR", r"PRINTF\s*\(", r"getenv\s*\("]
# unsigned->float cast: (float)( <expr with unsigned> ); rough detector on code lines
UNSIGNED_CAST = re.compile(r"\(float\)\s*\(\s*(?:[A-Za-z_]\w*\s*\*\s*)?(?:unsigned|uint\d+_t|size_t)|"
                           r"\(float\)\s*\(\s*[A-Za-z_]\w*\s*\)\s*\(\s*uint")
print("\n=== banned primitive scan on v2174 ADDED lines (code, comments excluded where noted) ===")
added = []
for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a74, b74, autojunk=False).get_opcodes():
    if tag in ("insert", "replace"):
        for k in range(j1, j2):
            added.append((k + 1, b74[k].rstrip("\n")))
for pat in BANNED:
    rx = re.compile(pat)
    hits = [(ln, s) for ln, s in added if rx.search(s)]
    print(f"  {pat:34s} hits={len(hits)}")
    for ln, s in hits[:6]:
        print(f"      L{ln}: {s.strip()[:120]}")
for ln, s in added:
    code = s.split("//")[0]
    if UNSIGNED_CAST.search(code):
        print(f"  UNSIGNED_FLOAT_CAST L{ln}: {s.strip()[:140]}")

# global banned inventory in v2174 kernel (whole file) for context
whole = rd(OP / "v2174-add-i32-cid/op_kernel/radius.cpp").splitlines()
print("\n=== whole-file inventory v2174 (code+comments) ===")
for pat in BANNED:
    rx = re.compile(pat)
    hits = [(i + 1, s) for i, s in enumerate(whole) if rx.search(s)]
    print(f"  {pat:34s} hits={len(hits)}")
    for ln, s in hits[:4]:
        print(f"      L{ln}: {s.strip()[:120]}")

# structural counts
def count(pkg, pat, path="op_kernel/radius.cpp"):
    t = rd(OP / pkg / path)
    return len(re.findall(pat, t))

print("\n=== structural counts ===")
for p in ["v2136-c2-thin-unlock", "v2174-add-i32-cid", "v2188-c3-bulkarm",
          "v2177-s5-tail3del", "v2192-ms-tail3del"]:
    print(f"  {p:24s} noinline={count(p, r'\\bnoinline\\b'):3d} "
          f"PipeBarrier<PIPE_V>={count(p, r'PipeBarrier<PIPE_V>'):4d} "
          f"PipeBarrier<PIPE_ALL>={count(p, r'PipeBarrier<PIPE_ALL>'):4d} "
          f"CAST_FLOOR={count(p, r'CAST_FLOOR'):2d} CAST_TRUNC={count(p, r'CAST_TRUNC'):2d} "
          f"cidA={count(p, r'\\bcidA\\b'):3d}")
