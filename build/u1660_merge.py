# u1660_merge.py -- build ops/radius/v1660-union from v940 + the four disjoint patches
# Read-only on all existing packages. Writes only the new package.
import difflib, hashlib, shutil, sys
from pathlib import Path

ROOT = Path(r'D:\cann_gcc_2026_mfg')
OPS = ROOT / 'ops/radius'
BASE_PKG = 'v940-c2vec'
NEW_PKG = 'v1660-union'
# [2026-11-26 21:0x] v1640-cellsplit judged on the real platform (sid 6b0827f385ad43bbe033a648,
# 8/8 Pass, mean 33.50): c4 576.881 (-1.4%), c5 269.748 (+1.2%) => its pre-registered
# falsification `c4>=570 && c5>=255` hit on both limbs => value 0, family closed. DROPPED.
PKGS = ['v1650-c3nb2k', 'v1630-fullseg', 'v1620-us4qreg']

dst = OPS / NEW_PKG
(dst / 'op_host').mkdir(parents=True, exist_ok=True)
(dst / 'op_kernel').mkdir(parents=True, exist_ok=True)
for rel in ['op_host/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']:
    shutil.copyfile(OPS / BASE_PKG / rel, dst / rel)

base = (OPS / BASE_PKG / 'op_kernel/radius.cpp').read_text(encoding='utf-8').splitlines(keepends=True)

edits = []   # (i1, i2, newlines, pkg)
for p in PKGS:
    o = (OPS / p / 'op_kernel/radius.cpp').read_text(encoding='utf-8').splitlines(keepends=True)
    sm = difflib.SequenceMatcher(None, base, o, autojunk=False)
    regs = [(i1, i2, o[j1:j2]) for tag, i1, i2, j1, j2 in sm.get_opcodes() if tag != 'equal']
    print('%s: %d regions' % (p, len(regs)))
    for r in regs:
        edits.append((r[0], r[1], r[2], p))

# overlap check across packages (same-package neighbours are one contiguous object anyway)
for x in range(len(edits)):
    for y in range(x + 1, len(edits)):
        a, b = edits[x], edits[y]
        if a[3] == b[3]:
            continue
        lo_a, hi_a = a[0], a[1]
        lo_b, hi_b = b[0], b[1]
        # an insertion (lo==hi) at position p collides only if it is strictly inside the other span
        def collide(l1, h1, l2, h2):
            if h1 == l1:
                return l2 < l1 < h2
            if h2 == l2:
                return l1 < l2 < h1
            return max(l1, l2) < min(h1, h2)
        if collide(lo_a, hi_a, lo_b, hi_b):
            raise SystemExit('OVERLAP %s[%d,%d] vs %s[%d,%d]' % (a[3], lo_a, hi_a, b[3], lo_b, hi_b))
print('no cross-package overlap')

edits.sort(key=lambda e: (e[0], e[1]))
out, cur = [], 0
for i1, i2, new, p in edits:
    assert i1 >= cur, (i1, cur, p)
    out.extend(base[cur:i1])
    out.extend(new)
    cur = i2
out.extend(base[cur:])
merged = ''.join(out)

# ---- verify: merged == base with exactly those changes, and every pkg's new chunks are present ----
sm = difflib.SequenceMatcher(None, base, out, autojunk=False)
got = [tag for tag, i1, i2, j1, j2 in sm.get_opcodes() if tag != 'equal']
print('merged regions vs base: %d (expected %d)' % (len(got), len(edits)))
for i1, i2, new, p in edits:
    chunk = ''.join(new)
    if chunk and merged.count(chunk) < 1:
        raise SystemExit('MISSING chunk from ' + p)
print('all patched chunks present')

txt = merged
assert '\r\n' not in txt and '\r' not in txt, 'CRLF in merged text'
assert '(float)(' not in txt.replace('(float)(int32_t)', '(float)(int32_t)')
dstk = dst / 'op_kernel/radius.cpp'
dstk.write_text(txt, encoding='utf-8', newline='\n')
raw = dstk.read_bytes()
print('wrote %s  %d B  md5 %s  CR_LF=%d' % (dstk, len(raw), hashlib.md5(raw).hexdigest().upper(), raw.count(b'\r\n')))
