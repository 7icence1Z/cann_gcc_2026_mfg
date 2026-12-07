# -*- coding: utf-8 -*-
"""定位：`RadiusRunRange` 8 参体到底进没进（k%8==0 vs k%8!=0）。

锚：`RadiusRunRange`（8 参）函数体第一行打印 `@@A ENT`（含 a0/b0/a1/b1），
外加 `RadiusTile4Scan` / `RadiusGridScan` / `RadiusUbDirect` / `RadiusQueryCells` 四个臂的 hit。
"""
import importlib.util
import io
import os
import re
import subprocess
import sys
import zlib

ROOT = r'D:\cann_gcc_2026_mfg'
os.chdir(ROOT)
spec = importlib.util.spec_from_file_location('rs', os.path.join(ROOT, 'build', 'v2202_suite', 'run_suite.py'))
rs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rs)
ab = rs.ab
OUT = os.path.join(ROOT, 'build', 'v2295_out')
os.makedirs(OUT, exist_ok=True)
rs.INJ = list(rs.INJ)
rs.DECL = '#include <cstdio>\n' + rs.DECL

A_ENT = ('                                      int64_t a0, int64_t b0, int64_t a1, int64_t b1) {\n'
         '#ifdef RADIUS_HAVE_VEC')
N_ENT = ('                                      int64_t a0, int64_t b0, int64_t a1, int64_t b1) {\n'
         '    fprintf(stderr, "@@A ENT q0=%lld q1=%lld a0=%lld b0=%lld a1=%lld b1=%lld n=%lld k=%lld m=%lld\\n",'
         '(long long)qs0,(long long)qs1,(long long)a0,(long long)b0,(long long)a1,(long long)b1,'
         '(long long)a.n,(long long)a.k,(long long)a.m); fflush(stderr);\n'
         '#ifdef RADIUS_HAVE_VEC')

ARMS = [
    ('QC', ('        if (a.bx == 1 && a.by == 1 && armWorth &&\n'
            '            RadiusQueryCells<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'),
     ('        { const int _h = ((a.bx == 1 && a.by == 1 && armWorth) &&\n'
      '            RadiusQueryCells<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) ? 1 : 0;\n'
      '          if (_h) fprintf(stderr, "@@A QC bid=%lld\\n",(long long)a.bid); fflush(stderr);\n'
      '          if (_h) { return; } }')),
    ('UB', '        if (RadiusUbDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }',
     ('        { const int _h = RadiusUbDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1) ? 1 : 0;\n'
      '          if (_h) fprintf(stderr, "@@A UB bid=%lld\\n",(long long)a.bid); fflush(stderr);\n'
      '          if (_h) { return; } }')),
    ('T4', '                if (RadiusTile4Scan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }',
     ('                { const int _h = RadiusTile4Scan<DD, false>(a, qs0, qs1, a0, b0, a1, b1) ? 1 : 0;\n'
      '                  if (_h) fprintf(stderr, "@@A T4 bid=%lld\\n",(long long)a.bid); fflush(stderr);\n'
      '                  if (_h) { return; } }')),
    ('GS', '            if (RadiusGridScan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }',
     ('            { const int _h = RadiusGridScan<DD, false>(a, qs0, qs1, a0, b0, a1, b1) ? 1 : 0;\n'
      '              if (_h) fprintf(stderr, "@@A GS bid=%lld\\n",(long long)a.bid); fflush(stderr);\n'
      '              if (_h) { return; } }')),
]


def build(pkg, tag):
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in rs.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX'
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    for old, new in list(rs.INJ) + [(A_ENT, N_ENT)] + [(o, n) for _, o, n in ARMS]:
        assert core.count(old) == 1, '%s %s 命中 %d: %s' % (pkg, tag, core.count(old), old[:60])
        core = core.replace(old, new)
    parts = ['// 自动生成（build/v2295_ent.py）',
             '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
             rs.DECL, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
             '#define V2202_SHIM_INLINED 1', rs.SHIMBASE, rs.SHIMTXT, ABSSTUB,
             'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1', core,
             rs.RUNTIME, drv + rs.DUMP]
    tu = os.path.join(OUT, '_tu_ent_%s.cpp' % pkg)
    exe = os.path.join(OUT, '_ent_%s.exe' % pkg)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        errs = [l for l in ((p.stdout or '') + (p.stderr or '')).split('\n') if 'error:' in l]
        sys.stderr.write('\n'.join(errs[:8]) + '\n')
        raise SystemExit('编译失败 %s' % pkg)
    return exe


ABSSTUB = '''
namespace AscendC {
template <typename T>
inline void Abs(LocalTensor<T> dst, const LocalTensor<T> &src, uint32_t count) {
    for (uint32_t i = 0; i < count; ++i) {
        const T v = src.GetValue(i);
        dst.SetValue(i, v < (T)0 ? (T)(-v) : v);
    }
}
inline void DataCopy(LocalTensor<int32_t> dst, const LocalTensor<int32_t> &src, uint32_t count) {
    for (uint32_t i = 0; i < count; ++i) { dst.SetValue(i, src.GetValue(i)); }
}
}
'''

RE_ENT = re.compile(r'@@A ENT q0=(-?\d+) q1=(-?\d+) a0=(-?\d+) b0=(-?\d+) a1=(-?\d+) b1=(-?\d+) n=(\d+) k=(\d+) m=(\d+)')


def main():
    exe = build('v2285-c3-c6-combo', 'p')
    print('%-22s %-5s %-26s %-22s %s' % ('case', 'gold', 'ENT(q0..q1,a0,b0,a1,b1)', '臂(核数)', '备注'))
    print('-' * 120)
    for name, n, m, k, r in [('e-k12-n8192-m12288', 8192, 12288, 12, 0.126),
                             ('e-k16-n8192-m12288', 8192, 12288, 16, 0.126),
                             ('e-k17-n8192-m12288', 8192, 12288, 17, 0.126),
                             ('e-k20-n8192-m12288', 8192, 12288, 20, 0.126),
                             ('e-k16-n8192-m16128', 8192, 16128, 16, 0.126),
                             ('e-k30-n6000-m12288', 6000, 12288, 30, 2.0)]:
        case = ab.case_of(name, n, m, 2, k, r, ign=False, dtype='f32',
                          seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                          nohit=False, same=False, bx=1, by=1, half=400)[1]
        out = os.path.join(OUT, 'ent_%s.txt' % name)
        raw, err = ab.run(exe, case, out, 40, 0, 1, 0)
        if raw is None:
            print('%-22s CRASH %s' % (name, (err or '')[-80:]))
            continue
        ok, msg, det = rs.cmp_gold(raw, case)
        ents = RE_ENT.findall(err or '')
        hd = ents[0] if ents else ()
        arms = {}
        for t in ('QC', 'UB', 'T4', 'GS'):
            arms[t] = len(re.findall(r'@@A %s bid=' % t, err or ''))
        print('%-22s %-5s %-26s %-22s %s' % (
            name, 'OK' if ok is True else 'BAD',
            ('%s..%s,a0=%s,b0=%s,a1=%s,b1=%s' % hd[0:6]) if hd else 'ENT:无',
            ' '.join('%s:%d' % (t, v) for t, v in arms.items()),
            ('' if ok is True else (det or msg)[:40]) + (' ENT=%d' % len(ents))))


if __name__ == '__main__':
    main()
