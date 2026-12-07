# -*- coding: utf-8 -*-
# 隔离版单用例探针（防并发 agent 清 _out 造成假 CRASH）。
# 支持按 tag 在指定锚点插入 `return false`，逐段定位崩溃。
# 用法: python -B build/dbg_bisect.py <case> <bn> <tag[*reps]> ...
import io
import os
import subprocess
import sys
import zlib

# 子进程一律带超时：本臂死循环时不要挂住整个探针。
_ORIG_RUN = subprocess.run


class _TO(object):
    returncode = -9
    stdout = ''
    stderr = 'TIMEOUT'


def _run_to(*a, **k):
    k.setdefault('timeout', 40)
    try:
        return _ORIG_RUN(*a, **k)
    except subprocess.TimeoutExpired:
        return _TO()


subprocess.run = _run_to

ROOT = r'D:\cann_gcc_2026_mfg'
PKG = 'v2277-flat-idx'
ISO = os.path.join(ROOT, 'build', 'v2202_suite', '_iso_%d' % os.getpid())
os.makedirs(ISO, exist_ok=True)

sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'research', '2dtile'))
import run_suite as RS  # noqa: E402
import ab2dt as ab      # noqa: E402

RS.OUTD = ISO
ab.CASE = os.path.join(ISO, '_case_%d.txt' % os.getpid())

P = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
_RET = 'if (true) { return false; }   // @@TRIPWIRE@@\n'
_LIM = 'if ((int32_t)st >= %d) { return false; }   // @@TRIPWIRE@@\n'
A_P2TAIL = '        nRes = nEnd;\n'
A_P1 = '    // ---------- P1: bbox ----------\n'
A_RAMP = '    // ---------- 常数坡道 ----------\n'
A_P2 = '    // ---------- P2: 常驻扫描 ----------\n'
A_P3 = '    // ---------- P3'
A_GATHJ = '    // ---------- P5: 逐子格 ----------\n'
A_T1 = '        PipeBarrier<PIPE_V>();\n        // 本子格的查询（矩形谓词）\n'
A_T2 = '        PipeBarrier<PIPE_V>();\n        for (int32_t b = 0; b < nqS; b += NB) {\n'
A_T3 = '            Duplicate(rowI, (int32_t)-1, 2 * nb * kk8);\n'
A_T4 = '            Cast(u.hits.ReinterpretCast<int64_t>(), rowI, RoundMode::CAST_NONE, 2 * nb * kk8);\n'

PATCHES = {
    'u0': (A_P1, _RET), 'u1': (A_RAMP, _RET), 'u2': (A_P2, _RET),
    'u3': (A_P3, _RET), 'u4': (A_GATHJ, _RET),
    't1': (A_T1, _RET), 't2': (A_T2, _RET), 't3': (A_T3, _RET), 't4': (A_T4, _RET),
    'p0': (A_P2TAIL, _LIM % 0), 'p1': (A_P2TAIL, _LIM % 512),
    'p3': (A_P2TAIL, _LIM % 1536), 'p8': (A_P2TAIL, _LIM % 3584),
    'p16': (A_P2TAIL, _LIM % 7680), 'p24': (A_P2TAIL, _LIM % 11776),
}

case_name = sys.argv[1] if len(sys.argv) > 1 else 'csr-c4-d2k64-f32'
bn = int(sys.argv[2]) if len(sys.argv) > 2 else 40
tags = sys.argv[3:] or ['u0']

spec = None
for x in RS.CASES:
    if x[0] == case_name:
        spec = x
if spec is None:
    raise SystemExit('no such case: ' + case_name)
name, n, m, d, k, r, dt, ign, same, hf, bx, by, bns = spec
case = ab.case_of(name, n, m, d, k, r, ign=bool(ign), dtype=dt,
                  seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                  nohit=(name == 'nohit-d2k8-f32'), same=same, bx=bx, by=by, half=hf)[1]

base = io.open(P, encoding='utf-8', newline='').read()
assert '@@TRIPWIRE@@' not in base
try:
    for tag in tags:
        reps = 1
        if '*' in tag:
            tag, rs = tag.split('*')
            reps = int(rs)
        if tag == 'none':
            src = base
        else:
            anc, mark = PATCHES[tag]
            src = base.replace(anc, mark + anc, 1)
            assert src != base, 'anchor miss: ' + tag
        io.open(P, 'w', encoding='utf-8', newline='\n').write(src)
        exe, cdt = RS.build_exe(PKG, '_dbg')
        bad = 0
        last = {}
        for i in range(reps):
            out = os.path.join(ISO, 'o_%s_%d.txt' % (tag, i))
            raw, err = ab.run(exe, case, out, bn)
            last = ab.parse_stat(err or '')
            if raw is None:
                bad += 1
        print('%-5s crash %d/%d  csr=%s sort32=%s' % (
            tag, bad, reps, last.get('csr', '-'), last.get('sort32', '-')))
finally:
    io.open(P, 'w', encoding='utf-8', newline='\n').write(base)
