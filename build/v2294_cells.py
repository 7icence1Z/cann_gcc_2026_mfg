# -*- coding: utf-8 -*-
"""v2294 · B1 决策实验：c6 解开 `armWorth` 门后，cells 臂（`RadiusQueryCells`）是否可用。

两列同源同驱动（`v2285-c3-c6-combo`，`bn=40`，`probe=1`）：
  col-B = 基线（只插 `@@A QC` 打印）
  col-C = 强制 `armWorth = true`（唯一变量），看 cells 臂在 c6 形状上的 `ok` 率与算子计数
判据（预登记）：
  ① col-C 在所有 c6 用例上 `QC hit=40/40`、`Σnq == m`、golden diff=0；
  ② cells 臂的算子计数（`get/set/vec/cmp/gmsk`）显著低于基线 `GS` 臂 —— 用价律
     `64.6+0.036L` 把 `vec` 折成 cycle 粗估，要求 **≥1.6×** 才值得建包；
  ③ 任何一格 `ok<40` 或 golden 不符 ⇒ B1 否决，改走 B2（first-K 提前收工）。

用法：python -B build\v2294_cells.py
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

PKG = 'v2285-c3-c6-combo'
rs.INJ = list(rs.INJ)
rs.DECL = '#include <cstdio>\n' + rs.DECL

A_AW = ('        bool armWorth = ((float)a.n * (0.156f - 6.0f / 128.0f) - 1400.0f\n'
        '                         - (float)a.n * 128.0f / (float)a.m) > 0.0f;')
# 探针：强制放行（唯一变量），并记下原式取值
N_AW = ('        const bool armWorth0 = ((float)a.n * (0.156f - 6.0f / 128.0f) - 1400.0f\n'
        '                         - (float)a.n * 128.0f / (float)a.m) > 0.0f;\n'
        '        const bool armWorth = true;\n'
        '        fprintf(stderr, "@@AW aw0=%d n=%d m=%d k=%d\\n", (int)armWorth0, (int)a.n, (int)a.m, (int)a.k); fflush(stderr);')

A_QC = ('        if (a.bx == 1 && a.by == 1 && armWorth &&\n'
        '            RadiusQueryCells<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }')
N_QC = ('        { const int _h = ((a.bx == 1 && a.by == 1 && armWorth) &&\n'
        '            RadiusQueryCells<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) ? 1 : 0;\n'
        '          fprintf(stderr, "@@A QC hit=%d bid=%d q0=%d q1=%d n=%d k=%d m=%d aw=%d\\n", '
        '(int)_h,(int)a.bid,(int)a.q0,(int)a.q1,(int)a.n,(int)a.k,(int)a.m,(int)armWorth); fflush(stderr);\n'
        '          if (_h) { return; } }')

A_GS = '            if (RadiusGridScan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'
N_GS = ('            { const int _h = RadiusGridScan<DD, false>(a, qs0, qs1, a0, b0, a1, b1) ? 1 : 0;\n'
        '              fprintf(stderr, "@@A GS hit=%d bid=%d q0=%d q1=%d n=%d k=%d m=%d aw=-9\\n", '
        '(int)_h,(int)a.bid,(int)a.q0,(int)a.q1,(int)a.n,(int)a.k,(int)a.m); fflush(stderr);\n'
        '              if (_h) { return; } }')

RE_A = re.compile(r'@@A (\w+) hit=(-?\d+) bid=(-?\d+) q0=(-?\d+) q1=(-?\d+) n=(\d+) k=(\d+) m=(\d+) aw=(-?\d+)')
RE_STAT = re.compile(r'STAT dc=(\d+) get=(\d+) set=(\d+) vec=(\d+)')
RE_ST2 = re.compile(r'ST2 gath=(\d+) dcCalls=(\d+) sf=(\d+) wait=(\d+) bar=(\d+) getGM=(\d+)')
RE_ST3 = re.compile(r'ST3 cmp=(\d+) gmsk=(\d+) cvi=(\d+)')

CASES = []
for k in (8, 16, 24, 32):
    for n in (4096, 6000, 8192):
        for m in (4096, 12000):
            CASES.append(('c-k%-2d-n%d-m%d-sp' % (k, n, m), n, m, k, 0.126))
            CASES.append(('c-k%-2d-n%d-m%d-dn' % (k, n, m), n, m, k, 2.0))
CASES.append(('c-k16-n8k-m12k-vd', 8192, 12000, 16, 30.0))


def build_exe(pkg, tag, anchors):
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in rs.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX: %s' % old[:50]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    for old, new in list(rs.INJ) + anchors:
        assert core.count(old) == 1, '%s 命中 %d: %s' % (tag, core.count(old), old[:70])
        core = core.replace(old, new)
    parts = ['// 自动生成（build/v2294_cells.py） pkg=%s tag=%s' % (pkg, tag),
             '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
             rs.DECL, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
             '#define V2202_SHIM_INLINED 1', rs.SHIMBASE, rs.SHIMTXT, ABSSTUB,
             'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1', core,
             rs.RUNTIME, drv + rs.DUMP]
    tu = os.path.join(rs.OUTD, '_tu_%s_%s.cpp' % (pkg, tag))
    exe = os.path.join(rs.OUTD, '_%s_%s.exe' % (pkg, tag))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        errs = [l for l in ((p.stdout or '') + (p.stderr or '')).split('\n') if 'error:' in l]
        sys.stderr.write('\n'.join(errs[:12]) + '\n')
        raise SystemExit('编译失败: %s' % tag)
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


def one(exe, name, n, m, k, r):
    case = ab.case_of(name, n, m, 2, k, r, ign=False, dtype='f32',
                      seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                      nohit=False, same=False, bx=1, by=1, half=400)[1]
    out = os.path.join(rs.OUTD, 'cells_%s.txt' % name)
    raw, err = ab.run(exe, case, out, 40, 0, 1, 0)
    if raw is None:
        return {'crash': (err or '')[-160:]}
    ok, msg, det = rs.cmp_gold(raw, case)
    recs = RE_A.findall(err or '')
    d = {'ok': ok, 'det': ('' if ok is True else (det or msg)[:60])}
    for tag in ('QC', 'GS'):
        hits = 0
        tot = 0
        s = 0
        for t, h, bid, q0, q1, rn, rk, rm, aw in recs:
            if t == tag:
                tot += 1
                if int(h) == 1:
                    hits += 1
                    s += int(q1) - int(q0)
        d[tag] = (hits, tot, s)
    for key, rex in (('stat', RE_STAT), ('st2', RE_ST2), ('st3', RE_ST3)):
        mm = rex.search(err or '')
        d[key] = tuple(int(x) for x in mm.groups()) if mm else ()
    return d


def main():
    os.makedirs(rs.OUTD, exist_ok=True)
    eb = build_exe(PKG, 'base', [(A_QC, N_QC), (A_GS, N_GS)])
    ec = build_exe(PKG, 'cells', [(A_AW, N_AW), (A_QC, N_QC), (A_GS, N_GS)])
    print('编译 base/cells: OK  (%d 用例)' % len(CASES))
    print('%-22s %-4s %-4s %-9s %-9s %-8s %-8s %-7s %s' % (
        'case', 'g-B', 'g-C', 'QC-C', 'GS-B', 'vecB', 'vecC', 'gmskC', '备注'))
    print('-' * 124)
    bad = 0
    ratios = []
    for name, n, m, k, r in CASES:
        b = one(eb, name, n, m, k, r)
        c = one(ec, name, n, m, k, r)
        if b.get('crash') or c.get('crash'):
            bad += 1
            print('%-22s %s' % (name, (b.get('crash') or c.get('crash'))[:90]))
            continue
        if b['ok'] is not True or c['ok'] is not True:
            bad += 1
        vb = b['stat'][3] if b['stat'] else -1
        vc = c['stat'][3] if c['stat'] else -1
        gc = c['st3'][1] if c['st3'] else -1
        qc = c['QC']
        ges = b['GS']
        if qc[1] and qc[0] == qc[1] and vb > 0 and vc > 0:
            ratios.append((name, float(vb) / float(vc)))
        print('%-22s %-4s %-4s %-9s %-9s %-8d %-8d %-7d %s' % (
            name, 'OK' if b['ok'] is True else 'BAD', 'OK' if c['ok'] is True else 'BAD',
            '%d/%d' % (qc[0], qc[1]), '%d/%d' % (ges[0], ges[1]),
            vb, vc, gc, (b['det'] or c['det'])))
    print('-' * 124)
    if ratios:
        rs_ = sorted(x[1] for x in ratios)
        print('vecB/vecC: min %.2f / med %.2f / max %.2f （共 %d 格）' % (
            rs_[0], rs_[len(rs_) // 2], rs_[-1], len(rs_)))
    print('RESULT: %s' % ('PASS' if bad == 0 else 'FAIL(%d)' % bad))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
