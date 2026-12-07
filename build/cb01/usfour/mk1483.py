# -*- coding: utf-8 -*-
"""Materialise ops/radius/v1483-stack1 = ops/radius/v1480-stack1 minus the `qyplane` mechanism.

The deletion is defined as five exact hunks, each anchored on a string asserted to occur
exactly once, and the *replacement* text is taken **verbatim from v940-c2vec** so that the
resulting `diff v1483 v940` contains only {stack2, gmask, lchain}.

Why qyplane has to go: A2 `DataCopyPad` only supports `PaddingMode::Normal` (pads *every*
block up to 32 B; dummy = that block's first element), so `blockLen=4 (or 2) , blockCount=nq,
dstStride=0` does NOT land a dense `nq`-element column in UB — it lands at stride 32 B.
The local shim does not model that, hence v1480's green gates say nothing about it.
"""
import hashlib
import io
import os
import shutil

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
SRC = os.path.join(ROOT, "ops", "radius", "v1480-stack1")
BASE = os.path.join(ROOT, "ops", "radius", "v940-c2vec")
DST = os.path.join(ROOT, "ops", "radius", "v1483-stack1")


def rd(p):
    t = io.open(p, encoding="utf-8", newline="").read()
    assert "\r" not in t, "CRLF/CR in %s" % p
    return t


def wr(p, t):
    assert "\r" not in t
    with io.open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(t)


def uniq(lines, needle, what):
    hit = [i for i, l in enumerate(lines) if needle in l]
    assert len(hit) == 1, "%s: %d hits (%r)" % (what, len(hit), needle)
    return hit[0]


def find1(lines, pred, what):
    hit = [i for i, l in enumerate(lines) if pred(lines, i, l)]
    assert len(hit) == 1, "%s: %d hits" % (what, len(hit))
    return hit[0]


HDR = "for (int64_t q = 0; q < nq; ++q) {"


def pred_base(L, i, l):
    if l.strip() != HDR or i + 14 >= len(L):
        return False
    return (L[i + 1].strip() == "if (FP16) {"
            and L[i + 14].strip() == "qct.SetValue((uint32_t)q, 0u);")


def pred_qflonly(L, i, l):
    return (l.strip() == HDR and i + 1 < len(L)
            and L[i + 1].strip() == "qct.SetValue((uint32_t)q, 0u);")


base_lines = rd(os.path.join(BASE, "op_kernel", "radius.cpp")).split("\n")
src_path = os.path.join(SRC, "op_kernel", "radius.cpp")
src = rd(src_path)
assert "RadiusHalf2Float" in src, "baseline helper gone"
lines = src.split("\n")
n0 = len(lines)

# ---- the baseline y-read loop, verbatim from v940 (L1136..L1154, 1-based) ----
i_base = find1(base_lines, pred_base, "v940 y-read loop")
assert base_lines[i_base + 1].strip() == "if (FP16) {", base_lines[i_base + 1]
assert base_lines[i_base + 14].strip() == "qct.SetValue((uint32_t)q, 0u);", base_lines[i_base + 13]
assert base_lines[i_base + 18] == "        }", repr(base_lines[i_base + 18])
BASE_LOOP = base_lines[i_base:i_base + 19]
assert len(BASE_LOOP) == 19

killed = []

# ---- hunk 1: the three fp16 y half slots ----
a = uniq(lines, "// ===== [v1400-qyplane] fp16 查询点 y 的半精度落点", "hunk1 anchor")
blk = lines[a:a + 7]
assert sum("const uint32_t oQYH" in l for l in blk) == 3, blk
assert blk[0].lstrip().startswith("// ====="), blk[0]
assert "oQYH2" in lines[a + 6], lines[a + 6]
assert "[v1460]" in lines[a + 7], lines[a + 7]      # next thing after the deleted slots is gmask's
del lines[a:a + 7]
killed.append(("oQYH0/1/2 slots", 7, blk))

# ---- hunk 2: the six fp16 tensor views ----
a = uniq(lines, "// [v1400-qyplane] fp16 侧：DMA 落点用", "hunk2 anchor")
blk = lines[a:a + 10]
assert sum("qyh" in l for l in blk) == 6, blk
del lines[a:a + 10]
killed.append(("qyh0u/1u/2u + qyh0/1/2", 10, blk))

# ---- hunk 3: the y GM views ----
a = uniq(lines, "// [v1400-qyplane] 查询点 y 的 GM 视图", "hunk3 anchor")
blk = lines[a:a + 5]
assert "gqy.SetGlobalBuffer" in blk[2] and "gqyh.SetGlobalBuffer" in blk[4], blk
del lines[a:a + 5]
killed.append(("gqy + gqyh", 5, blk))

# ---- hunk 4: the whole DMA fill block (comment banner + { ... }) ----
a = uniq(lines, "// ===== [v1400-qyplane · 本包唯一变量] 查询点 y：逐查询标量读", "hunk4 anchor")
b = None
for j in range(a, a + 80):
    if lines[j].strip() == "for (int64_t q = 0; q < nq; ++q) {":
        b = j
        break
assert b is not None, "no loop after DMA block"
assert lines[b - 1] == "        }", repr(lines[b - 1])
blk = lines[a:b]
assert any("QYPLANE_PROBE_ANCHOR" in l for l in blk)
assert any("blockLen = 2u" in l for l in blk) and any("blockLen = 4u" in l for l in blk)
del lines[a:b]
killed.append(("DMA fill block (fp16+fp32)", len(blk), blk[:3] + ["..."] + blk[-2:]))
# ---- hunk 5: restore the baseline y-read into the per-query loop ----
a = find1(lines, pred_qflonly, "hunk5 qct/qfl-only loop")
blk = lines[a:a + 7]
assert blk[0].strip() == "for (int64_t q = 0; q < nq; ++q) {", blk[0]
assert blk[1].strip() == "qct.SetValue((uint32_t)q, 0u);", blk[1]
assert blk[5] == "        }", repr(blk[5])
del lines[a:a + 7]
lines[a:a] = BASE_LOOP
killed.append(("qct/qfl-only loop -> baseline y-read loop", -19, []))

out = "\n".join(lines)
assert "[v1400-qyplane" not in out, "qyplane banner left"
for sym in ("oQYH", "qyh", "gqy"):
    assert sym not in out, "symbol %s left: %s" % (
        sym, [l for l in out.split("\n") if sym in l][:3])
assert "QYPLANE_PROBE_ANCHOR" not in out

# ---- emit the package ----
if os.path.isdir(DST):
    shutil.rmtree(DST)
os.makedirs(DST)
for sub in ("op_host", "op_kernel"):
    os.makedirs(os.path.join(DST, sub))
for rel in ("op_host/radius.cpp", "op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h"):
    shutil.copyfile(os.path.join(SRC, rel), os.path.join(DST, rel))
wr(os.path.join(DST, "op_kernel", "radius.cpp"), out)

print("hunks removed (v1480 -> v1483):")
for name, n, sample in killed:
    print("  %-42s %4d lines" % (name, n))
    if sample and n > 0 and n <= 10:
        for l in sample:
            print("      | " + l)
print()
print("lines  v1480=%d  v1483=%d  v940=%d" % (n0, len(out.split("\n")), len(base_lines)))
print("bytes  v1480=%d  v1483=%d  v940=%d" % (
    os.path.getsize(src_path), len(out.encode("utf-8")),
    os.path.getsize(os.path.join(BASE, "op_kernel", "radius.cpp"))))
d = hashlib.md5(out.encode("utf-8")).hexdigest().upper()
print("md5    v1483 kernel = %s" % d)
for rel in ("op_host/radius.cpp", "op_kernel/radius.cpp", "op_kernel/radius_tiling.h",
            "op_kernel/tiling_key_radius.h"):
    p = os.path.join(DST, rel)
    b = open(p, "rb").read()
    print("  %-30s %8d B  CRLF=%d  md5=%s" % (
        rel, len(b), b.count(b"\r\n"),
        hashlib.md5(b).hexdigest().upper()))
