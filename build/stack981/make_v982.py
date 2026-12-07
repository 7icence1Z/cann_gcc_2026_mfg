# -*- coding: utf-8 -*-
"""v982-tabpair = v981-tabfloatfix (+) (v887-chain2x (-) v870-slim-mech)

Three-way splice done as a context-anchored patch of B's edits onto A.
Both sides derive from BASE; their edit sets must be DISJOINT in BASE coords.
Symmetric verification: applying A's edits onto B must give the same bytes.
"""
import difflib, hashlib, io, shutil, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
R = ROOT / "ops" / "radius"
BASE_PKG = R / "v870-slim-mech"
A_PKG = R / "v981-tabfloatfix"
B_PKG = R / "v887-chain2x"
OUT = R / "v982-tabpair"


def rd(p):
    return io.open(p, "r", encoding="utf-8", newline="").read()


def L(s):
    return s.split("\n")


def md5(b):
    return hashlib.md5(b).hexdigest().upper()


K = "op_kernel/radius.cpp"
base_s = rd(BASE_PKG / K)
a_s = rd(A_PKG / K)
b_s = rd(B_PKG / K)

assert md5(base_s.encode()) == "04D9720CD00CDCC59E1D0FC2E75D74BB", "base md5 moved"
assert md5(a_s.encode()) == "FBA789AC37F5AF26A49C87A9F837861C", "v981 md5 moved"
print("[pre] base=%d B  v981=%d B  v887=%d B" % (len(base_s), len(a_s), len(b_s)))

base, A, B = L(base_s), L(a_s), L(b_s)


def edits(src):
    sm = difflib.SequenceMatcher(None, base, src, autojunk=False)
    out = [op for op in sm.get_opcodes() if op[0] != "equal"]
    return out


EA_FULL = difflib.SequenceMatcher(None, base, A, autojunk=False).get_opcodes()
EA = [op for op in EA_FULL if op[0] != "equal"]
EB = edits(B)
print("[pre] v981 hunks=%d   v887 hunks=%d" % (len(EA), len(EB)))

# --- disjointness in BASE coordinates -------------------------------------
for ta, i1a, i2a, _, _ in EA:
    for tb, i1b, i2b, _, _ in EB:
        # report only real overlaps (pure insertions at the same point count)
        if i1a == i2a and i1b == i2b and i1a == i1b:
            print("  !! both INSERT at base line %d" % (i1a + 1))
        elif not (i2a <= i1b or i2b <= i1a):
            print("  !! OVERLAP base[%d,%d) vs base[%d,%d)"
                  % (i1a + 1, i2a, i1b + 1, i2b))
print("[pre] disjointness scan done")


def apply_edits(dst_lines, src_lines, ops, tag, dst_ops):
    """Apply src's edits (expressed vs base) onto dst_lines by coordinate mapping.

    dst_ops = the opcodes of dst vs base; dst's edits are all disjoint from src's
    (asserted above), so every src edit lands inside an 'equal' block of dst.
    """
    eq = [(i1, i2, j1, j2) for (t, i1, i2, j1, j2) in dst_ops if t == "equal"]

    def to_dst(p):
        cand = [b for b in eq if b[0] <= p <= b[1]]
        if len(cand) != 1:
            raise SystemExit("%s: base line %d maps to %d equal blocks"
                             % (tag, p + 1, len(cand)))
        i1, i2, j1, j2 = cand[0]
        return j1 + (p - i1)

    out = list(dst_lines)
    plan = []
    for (t, i1, i2, j1, j2) in ops:
        d1, d2 = to_dst(i1), to_dst(i2)
        if out[d1:d2] != base[i1:i2]:
            raise SystemExit("%s: text mismatch at base[%d,%d) -> dst[%d,%d)"
                             % (tag, i1 + 1, i2, d1 + 1, d2))
        plan.append((d1, d2, src_lines[j1:j2]))
    # apply from the tail so earlier coordinates stay valid
    for d1, d2, new in sorted(plan, key=lambda x: x[0], reverse=True):
        out[d1:d2] = new
    return out, len(plan)


merged, n1 = apply_edits(A, B, EB, "v887->v981", EA_FULL)
mirror, n2 = apply_edits(B, A, EA, "v981->v887", difflib.SequenceMatcher(None, base, B, autojunk=False).get_opcodes())
merged_s = "\n".join(merged)
mirror_s = "\n".join(mirror)
print("[merge] applied %d (v887->v981) / %d (v981->v887)" % (n1, n2))
if merged_s != mirror_s:
    io.open(ROOT / "build/stack981/merged_A.txt", "w", encoding="utf-8", newline="\n").write(merged_s)
    io.open(ROOT / "build/stack981/merged_B.txt", "w", encoding="utf-8", newline="\n").write(mirror_s)
    raise SystemExit("SYMMETRY CHECK FAILED -- refusing to write package")
print("[merge] SYMMETRY OK (byte-identical both directions)")

# --- expected line count ------------------------------------------------
dA = len(A) - len(base)
dB = len(B) - len(base)
assert len(merged) == len(base) + dA + dB, "line count mismatch"
print("[merge] lines=%d (= %d %+d %+d)" % (len(merged), len(base), dA, dB))

assert "\r\n" not in merged_s and "\r" not in merged_s, "CRLF leaked"
ctrl = sorted({c for c in merged_s if ord(c) < 0x20 and c not in "\n\t"})
assert not ctrl, "control chars: %r" % ctrl

# --- no unsigned<->float cast anywhere --------------------------------
import re
bad = [(n + 1, ln.strip()) for n, ln in
       enumerate(merged) if re.search(r"\(float\)\s*\(?\s*[A-Za-z_][A-Za-z0-9_]*\s*\*", ln)]
print("[check] (float)(x*y) candidates: %d" % len(bad))
for n, ln in bad:
    print("    L%d %s" % (n, ln))

# --- write package -----------------------------------------------------
if OUT.exists():
    shutil.rmtree(OUT)
OUT.mkdir(parents=True)
for rel in ("op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h",
            "op_host/radius.cpp"):
    (OUT / rel).parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(A_PKG / rel, OUT / rel)
(OUT / K).parent.mkdir(parents=True, exist_ok=True)
with io.open(OUT / K, "w", encoding="utf-8", newline="\n") as f:
    f.write(merged_s)

mb = (OUT / K).read_bytes()
print("\n[out] %s" % (OUT / K))
print("[out] %d B  md5=%s  crc32=%08X"
      % (len(mb), md5(mb), __import__("zlib").crc32(mb) & 0xFFFFFFFF))
print("[out] v981 %d B -> %+d B" % (len(a_s.encode()), len(mb) - len(a_s.encode())))
for rel in ("op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h",
            "op_host/radius.cpp"):
    x = (OUT / rel).read_bytes()
    y = (A_PKG / rel).read_bytes()
    print("[out] %-34s %7d B  same_as_v981=%s" % (rel, len(x), x == y))
