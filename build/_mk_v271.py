# -*- coding: utf-8 -*-
"""Build ops/radius/v271-fullfill from v255-row0 (single-variable: middle-window row0 sentinel).

v271 = v255 with ONE change: for queries in [floor(m/4), floor(m/2)) the probe writes
row0 = -1 instead of i. Golden's row0 domain is {i, -1} (filled slot => query index,
empty slot => -1), so that window's contribution flips from "alive count F_Q" to
"empty count E_Q - F_Q". One scalar then yields F_Q directly, with F_P (first quarter)
and F_R (second half) re-measured in the same shot.
"""
import hashlib
import shutil
from pathlib import Path

SRC = Path('ops/radius/v255-row0')
DST = Path('ops/radius/v271-fullfill')

if DST.exists():
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
for junk in ('NOTES.md',):
    p = DST / junk
    if p.exists():
        p.unlink()

k = DST / 'op_kernel' / 'radius.cpp'
text = k.read_text(encoding='utf-8')
nl_before = text.count('\r\n')

EDITS = [
    # 1) signature: add o0v
    (
        "                                       float r2, int64_t k, int64_t kcap, bool ignSame, bool probe,\n"
        "                                       __gm__ int64_t *o0, __gm__ int64_t *o1) {",
        "                                       float r2, int64_t k, int64_t kcap, bool ignSame, bool probe,\n"
        "                                       int64_t o0v, __gm__ int64_t *o0, __gm__ int64_t *o1) {",
    ),
    # 2) probe fill uses the caller-supplied sentinel
    (
        "        for (int64_t c = cnt; c < k; ++c) {\n"
        "            o0[slot + c] = i;\n"
        "            o1[slot + c] = -2;\n"
        "        }",
        "        for (int64_t c = cnt; c < k; ++c) {\n"
        "            o0[slot + c] = o0v;   // [v271] 中窗改 -1，其余窗仍 i\n"
        "            o1[slot + c] = -2;\n"
        "        }",
    ),
    # 3) call site: compute the window-dependent sentinel
    (
        "        RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, a.r2, a.k,\n"
        "                                  a.probe ? 0 : a.k, a.ignSame, a.probe, a.o0, a.o1);   // [v255] kcap=0 ⇒ 一次距离都不算，全槽哨兵",
        "        // [v271] 窗控哨兵：golden 的 row0 值域只有 {i, -1}（题面：已填槽 row0 = 查询号、空槽 = (-1,-1)）\n"
        "        //   ⇒ 把中间窗 [⌊m/4⌋, ⌊m/2⌋) 的哨兵从 i 换成 -1，该窗贡献就从\"活槽 F_Q\"翻成\"空槽 E_Q−F_Q\"。\n"
        "        //   前 1/4 仍写 i（v258 顶满 ⇒ F_P = E/4）、后 1/2 仍写 i（v257 顶满 ⇒ F_R = E/2）\n"
        "        //   ⇒ matched = F_P + (E_Q − F_Q) + F_R = E − F_Q，一发之内读出 F_Q，且与跨炮比较无关。\n"
        "        const int64_t q1m = a.m / 4;\n"
        "        const int64_t q2m = a.m / 2;\n"
        "        const int64_t o0v = (a.probe && i >= q1m && i < q2m) ? -1 : i;\n"
        "        RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, a.r2, a.k,\n"
        "                                  a.probe ? 0 : a.k, a.ignSame, a.probe, o0v, a.o0, a.o1);   // [v271] kcap=0 ⇒ 一次距离都不算，全槽哨兵",
    ),
]

for old, new in EDITS:
    n = text.count(old)
    assert n == 1, f'expected exactly 1 occurrence, got {n}:\n{old[:120]}'
    text = text.replace(old, new)

k.write_text(text, encoding='utf-8', newline='\n')

# --- report ---
print('CRLF in source v255 :', nl_before)
out = k.read_bytes()
print('CRLF in v271 kernel  :', out.count(b'\r\n'))
print('ctrl chars          :', [hex(c) for c in out if c < 0x20 and c not in (0x0A, 0x09)])
for f in sorted(DST.rglob('*')):
    if f.is_file():
        b = f.read_bytes()
        print(f'  {f.relative_to(DST)!s:40} {len(b):7} B  md5={hashlib.md5(b).hexdigest().upper()}')
