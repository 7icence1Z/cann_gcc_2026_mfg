# -*- coding: utf-8 -*-
"""Build ops/radius/v220-fulllocal.

Base = ops/radius/v115-suffixlocal (8 files, byte copy).
Only `op_kernel/radius.cpp` is patched:

  * scan pool   : suffix [ptr_x[b], n)  ->  full [0, n)        (scan start constant 0)
  * row1 / self-exclusion origin : scan start -> xloc = ptr_x[b] (batch-local origin)

The two edits are one coupled change: the search pool must cover every point
(coverage = v169-fullscan) while row1 / the self-exclusion keep using the
batch-local origin (matrix cell `full-attrlocal-local-scan`).
"""
import hashlib
import io
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / 'ops' / 'radius' / 'v115-suffixlocal'
DST = ROOT / 'ops' / 'radius' / 'v220-fulllocal'

FILES = [
    'CMakeLists.txt', 'README.md',
    'op_host/CMakeLists.txt', 'op_host/radius.cpp',
    'op_kernel/CMakeLists.txt', 'op_kernel/radius.cpp',
    'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h',
]

# ---------------------------------------------------------------- 1. byte copy
if DST.exists():
    shutil.rmtree(DST)
DST.mkdir(parents=True)
for rel in FILES:
    d = DST / rel
    d.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(SRC / rel, d)   # binary copy => byte identical


def md5(p):
    return hashlib.md5(p.read_bytes()).hexdigest()


for rel in FILES:
    assert md5(SRC / rel) == md5(DST / rel), rel
print('[copy] 8 files byte-identical to v115')


def patch(text, old, new, tag):
    assert text.count(old) == 1, '%s: count=%d' % (tag, text.count(old))
    return text.replace(old, new)


kp = DST / 'op_kernel' / 'radius.cpp'
raw = kp.read_bytes()
assert b'\r\n' not in raw, 'source already CRLF?!'
assert b'\r' not in raw, 'stray CR in source'
txt = raw.decode('utf-8')

# --- 1) RadiusScanQuery: new parameter `xloc` (row1 / self-exclusion origin).
txt = patch(
    txt,
    '// 一条查询的完整扫描：从 xb 扫到 xe，收满 k 就停，剩下的槽位填 (-1,-1)。\n',
    '// 一条查询的完整扫描：从 xb 扫到 xe（v220 下 xb 恒 0 ⇒ 池 = 全部 [0,n)），收满 k 就停，\n'
    '// 剩下的槽位填 (-1,-1)。xloc 是 row1 与自剔除的**局部原点**，与扫描起点 xb 解耦：\n'
    '//   v115: row1 = j - xb（原点 = 扫描起点）；v220: row1 = j - xloc，xb = 0、xloc = ptr_x[b]。\n',
    'doc-comment')

txt = patch(
    txt,
    '__aicore__ inline void RadiusScanQuery(int64_t i, int64_t xb, int64_t xe, int64_t yb,\n'
    '                                       __gm__ uint8_t *xbase,\n',
    '__aicore__ inline void RadiusScanQuery(int64_t i, int64_t xb, int64_t xe, int64_t yb,\n'
    '                                       int64_t xloc,\n'
    '                                       __gm__ uint8_t *xbase,\n',
    'signature')

# --- 2) the 5 self-exclusion tests: xb -> xloc
for n in (0, 1, 2, 3):
    txt = patch(txt,
                '                if (!(ignSame && ((j + %d) - xb) == (i - yb))) {\n' % n,
                '                if (!(ignSame && ((j + %d) - xloc) == (i - yb))) {\n' % n,
                'excl-unrolled-%d' % n)
txt = patch(txt,
            '                if (!(ignSame && (j - xb) == (i - yb))) {\n',
            '                if (!(ignSame && (j - xloc) == (i - yb))) {\n',
            'excl-tail')

# --- 3) the 5 row1 writes: j -> j - xloc
for n in (0, 1, 2, 3):
    txt = patch(txt,
                '                    o1[slot + cnt] = j + %d;\n' % n,
                '                    o1[slot + cnt] = j + %d - xloc;   // [v220] row1 = 批内局部号\n' % n,
                'row1-unrolled-%d' % n)
txt = patch(txt,
            '                    o1[slot + cnt] = j;\n',
            '                    o1[slot + cnt] = j - xloc;       // [v220] row1 = 批内局部号\n',
            'row1-tail')

# --- 4) scan window: pool [0, n) always; xloc = ptr_x[b] only when seg is open
old_win = (
    '        const int64_t yb = a.seg ? a.py[b] : 0;\n'
    '        int64_t xb = 0;\n'
    '        int64_t xe = a.n;\n'
    '        if (a.seg) {\n'
    '            if (b < a.bx) {\n'
    '                xb = a.px[b];\n'
    '                xe = a.n;          // [v84] 后缀窗：从本 batch 起点扫到数组末尾\n'
    '            } else {\n'
    '                xb = 0;\n'
    '                xe = 0;\n'
    '            }\n'
    '        }\n'
)
new_win = (
    '        const int64_t yb = a.seg ? a.py[b] : 0;\n'
    '        // [v220] 扫描起点与 row1/自剔除的原点**解耦**：\n'
    '        //   * 扫描池恒为 [0, n)（xb = 0、xe = a.n）—— 覆盖面 = v169-fullscan；\n'
    '        //   * row1 / 自剔除用局部原点 xloc = ptr_x[b]（本批全局起点），不随扫描起点走。\n'
    '        const int64_t xb = 0;      // [v220] 扫描起点恒 0 ⇒ 池 = [0,n)（不再是后缀 [px[b],n)）\n'
    '        int64_t xe = a.n;\n'
    '        int64_t xloc = 0;          // [v220] 只喂 row1 与自剔除，不喂扫描起点\n'
    '        if (b >= a.bx) {\n'
    '            xe = 0;                // 越界批：整段 (-1,-1)（矩阵 beyond=\'empty\'，与 seg 无关）\n'
    '        } else if (a.seg) {\n'
    '            xloc = a.px[b];        // [v220] seg 开才减 ptr_x[b]；bx==1 ⇒ xloc 恒 0\n'
    '        }\n'
)
txt = patch(txt, old_win, new_win, 'scan-window')

# --- 5) call site
txt = patch(
    txt,
    '        RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, a.r2, a.k, a.ignSame, a.o0, a.o1);\n',
    '        RadiusScanQuery<DD, FP16>(i, xb, xe, yb, xloc, a.x, y0, y1, y2, a.r2, a.k, a.ignSame, a.o0, a.o1);\n',
    'call-site')

# ---------------------------------------------------------------- write (LF only)
with io.open(str(kp), 'w', encoding='utf-8', newline='\n') as f:
    f.write(txt)

data = kp.read_bytes()
assert b'\r\n' not in data, 'CRLF in written kernel'
assert b'\r' not in data, 'stray CR in written kernel'
w = data.decode('utf-8')
ctrl = [c for c in w if ord(c) < 0x20 and c not in '\n\t']
assert not ctrl, 'control chars: %r' % ctrl
print('[LF ] kernel: CRLF=0, bare CR=0, control chars=0')

# ---------------------------------------------------------------- report
kb = kp.read_bytes()
print('kernel md5=%s bytes=%d lines=%d' % (hashlib.md5(kb).hexdigest(), len(kb),
                                           w.count('\n')))
for rel in FILES:
    p = DST / rel
    print('  %s  %6d B  %s' % (md5(p), p.stat().st_size, rel))
print('[todo] NOTES.md 尚未写（等 diff + 门禁原文）')
