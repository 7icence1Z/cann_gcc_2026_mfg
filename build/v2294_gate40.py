# -*- coding: utf-8 -*-
"""v2294 验收探针（bn=40 判题拓扑）：父包 `v2285-c3-c6-combo` vs 子包 `v2294-c6-fast`。

七臂同锚：`QC`（cells）/ `UB`（UbDirect）/ `T4`（Tile4Scan）/ `GS`（GridScan）/ `VG`（VecGateScan），
外加"一个臂都没打印"记为 `OTH`（= 进 CSR 体或更早返回）。

判据（预登记，见包内 NOTES §预登记判据）：
  ① c6 形状类（`k%8==0 ∧ 4096<=n<=8192`）子包必须 `QC 40/40`，父包必须 `QC 0/40`；
  ② 每一格 `Σnq == m` 且 golden 逐字节 diff=0；
  ③ `k%8!=0`（10/12）与 `n>8192` 等窗口外格，两包路径必须**逐格相同**（证明唯一变量不外溢）。

用法：python -B build\v2294_gate40.py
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
OUT = os.path.join(ROOT, 'build', 'v2294_out')
os.makedirs(OUT, exist_ok=True)

PARENT = 'v2285-c3-c6-combo'
CHILD = 'v2294-c6-fast'
rs.INJ = list(rs.INJ)
rs.DECL = '#include <cstdio>\n' + rs.DECL


def pr(tag, expr, extra='aw=-9'):
    return ('{ const int _h = (%s) ? 1 : 0;\n'
            '  fprintf(stderr, "@@A %s hit=%%d bid=%%d q0=%%d q1=%%d n=%%d k=%%d m=%%d %s\\n", '
            '(int)_h,(int)a.bid,(int)a.q0,(int)a.q1,(int)a.n,(int)a.k,(int)a.m); fflush(stderr);\n'
            '  if (_h) { return%s; } }' % (expr, tag, extra, ' true' if False else ';'))


ANCH_Q = ('        if (a.bx == 1 && a.by == 1 && armWorth &&\n'
          '            RadiusQueryCells<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }')
ANCH_U = '        if (RadiusUbDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'
ANCH_T = '                if (RadiusTile4Scan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'
ANCH_G = '            if (RadiusGridScan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'
ANCH_V = '            RadiusVecGateScan<DD>(a, qs0, qs1, a0, b0, a1, b1);'


def wrap(tag, expr, ret='return'):
    return ('{ const int _h = (%s) ? 1 : 0;\n'
            '  fprintf(stderr, "@@A %s hit=%%d bid=%%d q0=%%d q1=%%d n=%%d k=%%d m=%%d aw=-9\\n", '
            '(int)_h,(int)a.bid,(int)a.q0,(int)a.q1,(int)a.n,(int)a.k,(int)a.m); fflush(stderr);\n'
            '  if (_h) { %s } }' % (expr, tag, ret))


ANCHORS = [
    (ANCH_Q, ('        { const int _h = ((a.bx == 1 && a.by == 1 && armWorth) &&\n'
              '            RadiusQueryCells<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) ? 1 : 0;\n'
              '          fprintf(stderr, "@@A QC hit=%d bid=%d q0=%d q1=%d n=%d k=%d m=%d aw=%d\\n", '
              '(int)_h,(int)a.bid,(int)a.q0,(int)a.q1,(int)a.n,(int)a.k,(int)a.m,(int)armWorth); fflush(stderr);\n'
              '          if (_h) { return; } }')),
    (ANCH_U, wrap('UB', 'RadiusUbDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)', 'return;')),
    (ANCH_T, wrap('T4', 'RadiusTile4Scan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)', 'return;')),
    (ANCH_G, wrap('GS', 'RadiusGridScan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)', 'return;')),
    (ANCH_V, ('            fprintf(stderr, "@@A VG hit=1 bid=%d q0=%d q1=%d n=%d k=%d m=%d aw=-9\\n", '
              '(int)a.bid,(int)a.q0,(int)a.q1,(int)a.n,(int)a.k,(int)a.m); fflush(stderr);\n'
              '            RadiusVecGateScan<DD>(a, qs0, qs1, a0, b0, a1, b1);')),
]

RE_A = re.compile(r'@@A (\w+) hit=(-?\d+) bid=(-?\d+) q0=(-?\d+) q1=(-?\d+) n=(\d+) k=(\d+) m=(\d+) aw=(-?\d+)')

CASES = []
for k in (8, 10, 12, 16, 24, 32):
    for n in (4096, 6000, 8192):
        for m in (4096, 12000):
            for r, rt in ((0.126, 'sp'), (2.0, 'dn')):
                CASES.append(('g-k%-2d-n%d-m%d-%s' % (k, n, m, rt), n, m, k, r, 0))
CASES.append(('g-k16-n8k-m12k-vd', 8192, 12000, 16, 30.0, 0))
CASES.append(('g-k16-n8k-m12k-ig', 8192, 12000, 16, 0.126, 1))
CASES.append(('g-k8-n4096-m12000-ig', 4096, 12000, 8, 2.0, 1))
CASES.append(('g-k16-n12000-out', 12000, 12000, 16, 2.0, 0))     # 窗口外（n>8192）
CASES.append(('g-k16-n3000-out', 3000, 12000, 16, 2.0, 0))       # 窗口外（n<4096）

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


def build_exe(pkg, tag):
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in rs.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX %s' % old[:40]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    for old, new in list(rs.INJ) + ANCHORS:
        assert core.count(old) == 1, '%s/%s 命中 %d: %s' % (pkg, tag, core.count(old), old[:60])
        core = core.replace(old, new)
    parts = ['// 自动生成（build/v2294_gate40.py） pkg=%s' % pkg,
             '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
             rs.DECL, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
             '#define V2202_SHIM_INLINED 1', rs.SHIMBASE, rs.SHIMTXT, ABSSTUB,
             'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1', core,
             rs.RUNTIME, drv + rs.DUMP]
    tu = os.path.join(OUT, '_tu_%s_g40.cpp' % pkg)
    exe = os.path.join(OUT, '_%s_g40.exe' % pkg)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        errs = [l for l in ((p.stdout or '') + (p.stderr or '')).split('\n') if 'error:' in l]
        sys.stderr.write('\n'.join(errs[:10]) + '\n')
        raise SystemExit('编译失败 %s' % pkg)
    return exe


def one(exe, name, n, m, k, r, ign):
    case = ab.case_of(name, n, m, 2, k, r, ign=bool(ign), dtype='f32',
                      seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                      nohit=False, same=False, bx=1, by=1, half=400)[1]
    out = os.path.join(OUT, 'g40_%s.txt' % name)
    raw, err = ab.run(exe, case, out, 40, 0, 1, 0)
    if raw is None:
        return None, ('CRASH ' + (err or '')[-100:])
    ok, msg, det = rs.cmp_gold(raw, case)
    recs = RE_A.findall(err or '')
    route = {}
    for tag, h, bid, q0, q1, rn, rk, rm, aw in recs:
        e = route.setdefault(tag, [0, 0, 0, aw])
        if int(h) == 1:
            e[0] += 1
            e[1] += int(q1) - int(q0)
        else:
            e[2] += 1
    if not recs:
        route['OTH'] = [40, -1, 0, '-']
    return (ok, route, ('' if ok is True else (det or msg)[:44]), m), ''


def main():
    ep = build_exe(PARENT, 'p')
    ec = build_exe(CHILD, 'c')
    print('编译父/子: OK  (%d 用例, bn=40)' % len(CASES))
    hdr = ('%-22s %-6s %-14s %-14s %-8s %-8s %s' %
           ('case', 'gold', '父路由(核/40)', '子路由(核/40)', 'Σnq子', 'Σnq==m', '备注'))
    print(hdr)
    print('-' * 126)
    bad = 0
    qc_full = 0
    qc_need = 0
    for name, n, m, k, r, ign in CASES:
        rp, e1 = one(ep, name, n, m, k, r, ign)
        rc, e2 = one(ec, name, n, m, k, r, ign)
        if rp is None or rc is None:
            bad += 1
            print('%-22s %s' % (name, e1 or e2))
            continue
        okp, routp, detp, _ = rp
        okc, routc, detc, _ = rc
        if okp is not True or okc is not True:
            bad += 1

        def fmt(route):
            if not route:
                return '-'
            return ' '.join('%s:%d' % (t, e[0]) for t, e in sorted(route.items()) if e[0] or e[2])
        sumnq = sum(e[1] for t, e in routc.items() if t != 'OTH' and e[0])
        oth = (not routc) or (list(routc.keys()) == ['OTH'])
        inm = 'OTH' if oth else ('OK' if sumnq == m else ('n=%d' % sumnq))
        inwin = (k % 8 == 0) and 4096 <= n <= 8192 and not oth
        qch = routc.get('QC', [0])[0]
        if inwin:
            qc_need += 1
            if qch == 40:
                qc_full += 1
            else:
                bad += 1
        note = []
        if fmt(routp) != fmt(routc) and not inwin:
            bad += 1
            note.append('窗口外路径变了!')
        if okc is not True:
            note.append(detc)
        if okp is not True:
            note.append('父:' + detp)
        print('%-22s %-6s %-14s %-14s %-8d %-8s %s' % (
            name, 'OK' if (okp is True and okc is True) else 'BAD',
            fmt(routp), fmt(routc), sumnq, inm, ' '.join(note)))
    print('-' * 126)
    print('c6 window (k%%8==0 and 4096<=n<=8192): child QC 40/40 on %d/%d' % (qc_full, qc_need))
    print('RESULT: %s' % ('PASS' if bad == 0 and qc_full == qc_need and qc_need > 0 else 'FAIL(%d)' % bad))
    return 0 if (bad == 0 and qc_full == qc_need and qc_need > 0) else 1


if __name__ == '__main__':
    sys.exit(main())
