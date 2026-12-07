# -*- coding: utf-8 -*-
"""v2294 第 1 步：c6 实际路径核实（v2285-c3-c6-combo，bn=40，probe=1 镜像判题机）。

给 7 个臂入口各插一条 `@@A` 打印，跑 c6 形状网格（k ∈ {8,12,16,24,32} × n ∈ {4096,6000,8192}
× m ∈ {4096,12000} × 稀疏/中密/稠密），回答两件事：
  ① c6 到底进哪条臂（`RadiusSmallDirect(th薄)` / `RadiusQueryCells` / `RadiusUbDirect` /
     `RadiusTile4Scan` / `RadiusGridScan` / `RadiusVecGateScan` / `RadiusGlobalCSR`）；
  ② 每臂的 `armWorth` 实际取值、进臂核数、`Σnq == m`、golden diff。

用法：python -B build\v2294_probe.py [--quick]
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


def mk(tag, call, decl='const RadiusCoreArgs &a'):
    """把 `call`（返回 bool 或 void）包成会打印的版本。"""
    return ('        { fprintf(stderr, "@@A %s fir=1 bid=%%d q0=%%d q1=%%d n=%%d k=%%d m=%%d aw=%%d\\n", '
            '(int)a.bid,(int)a.q0,(int)a.q1,(int)a.n,(int)a.k,(int)a.m,(int)armWorth); fflush(stderr); '
            '%s }' % (tag, call))


A_THIN = '                    bool hit = false;'
N_THIN = ('                    bool hit = false;\n'
          '                    fprintf(stderr, "@@A THIN fir=1 bid=%d q0=%d q1=%d n=%d k=%d m=%d aft=%d\\n", '
          '(int)bid,(int)q0,(int)q1,(int)fn,(int)fk,(int)fm,(int)(okEnt&&(kAli||(nq<=16&&nq*fk<=1024)))); fflush(stderr);')

A_SM = '        if (RadiusSmallDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'
N_SM = ('        { const int _h = RadiusSmallDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1) ? 1 : 0;\n'
        '          fprintf(stderr, "@@A SM hit=%d bid=%d q0=%d q1=%d n=%d k=%d m=%d aw=-9\\n", '
        '(int)_h,(int)a.bid,(int)a.q0,(int)a.q1,(int)a.n,(int)a.k,(int)a.m); fflush(stderr);\n'
        '          if (_h) { return; } }')

A_QC = ('        if (a.bx == 1 && a.by == 1 && armWorth &&\n'
        '            RadiusQueryCells<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }')
N_QC = ('        { const int _h = ((a.bx == 1 && a.by == 1 && armWorth) &&\n'
        '            RadiusQueryCells<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) ? 1 : 0;\n'
        '          fprintf(stderr, "@@A QC hit=%d bid=%d q0=%d q1=%d n=%d k=%d m=%d aw=%d\\n", '
        '(int)_h,(int)a.bid,(int)a.q0,(int)a.q1,(int)a.n,(int)a.k,(int)a.m,(int)armWorth); fflush(stderr);\n'
        '          if (_h) { return; } }')

A_UB = '        if (RadiusUbDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'
N_UB = ('        { const int _h = RadiusUbDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1) ? 1 : 0;\n'
        '          fprintf(stderr, "@@A UB hit=%d bid=%d q0=%d q1=%d n=%d k=%d m=%d aw=-9\\n", '
        '(int)_h,(int)a.bid,(int)a.q0,(int)a.q1,(int)a.n,(int)a.k,(int)a.m); fflush(stderr);\n'
        '          if (_h) { return; } }')

A_T4 = '                if (RadiusTile4Scan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'
N_T4 = ('                { const int _h = RadiusTile4Scan<DD, false>(a, qs0, qs1, a0, b0, a1, b1) ? 1 : 0;\n'
        '                  fprintf(stderr, "@@A T4 hit=%d bid=%d q0=%d q1=%d n=%d k=%d m=%d aw=-9\\n", '
        '(int)_h,(int)a.bid,(int)a.q0,(int)a.q1,(int)a.n,(int)a.k,(int)a.m); fflush(stderr);\n'
        '                  if (_h) { return; } }')

A_GS = '            if (RadiusGridScan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'
N_GS = ('            { const int _h = RadiusGridScan<DD, false>(a, qs0, qs1, a0, b0, a1, b1) ? 1 : 0;\n'
        '              fprintf(stderr, "@@A GS hit=%d bid=%d q0=%d q1=%d n=%d k=%d m=%d aw=-9\\n", '
        '(int)_h,(int)a.bid,(int)a.q0,(int)a.q1,(int)a.n,(int)a.k,(int)a.m); fflush(stderr);\n'
        '              if (_h) { return; } }')

A_VG = '            RadiusVecGateScan<DD>(a, qs0, qs1, a0, b0, a1, b1);'
N_VG = ('            fprintf(stderr, "@@A VG fir=1 bid=%d q0=%d q1=%d n=%d k=%d m=%d aw=-9\\n", '
        '(int)a.bid,(int)a.q0,(int)a.q1,(int)a.n,(int)a.k,(int)a.m); fflush(stderr);\n'
        '            RadiusVecGateScan<DD>(a, qs0, qs1, a0, b0, a1, b1);')

A_CSR = '                    if (RadiusGlobalCSR<2, false>(args_, DevSyncAll{})) { return; }'
N_CSR = ('                    { const int _h = RadiusGlobalCSR<2, false>(args_, DevSyncAll{}) ? 1 : 0;\n'
         '                      fprintf(stderr, "@@A CSR hit=%d bid=%d q0=%d q1=%d n=%d k=%d m=%d aw=-9\\n", '
         '(int)_h,(int)args_.bid,(int)args_.q0,(int)args_.q1,(int)args_.n,(int)args_.k,(int)args_.m); fflush(stderr);\n'
         '                      if (_h) { return; } }')

# 注：`Process` 的薄路径（L6163 `bool hit = false;`）在 CORE-END(5775) 之外，sim 不编译它。
# 静态判定：c6 `kAli=(k&7)!=0`、`nq=m/40>=65` ⇒ `nq*fk>1024` ⇒ 薄路径**不进**（m<=5120 且 k=8 才可能）。
ANCHORS = [(A_SM, N_SM), (A_QC, N_QC), (A_UB, N_UB),
           (A_T4, N_T4), (A_GS, N_GS), (A_VG, N_VG)]

RE_A = re.compile(r'@@A (\w+) (?:hit|fir)=(-?\d+) bid=(-?\d+) q0=(-?\d+) q1=(-?\d+) n=(\d+) k=(\d+) m=(\d+) (?:aw|aft)=(-?\d+)')

QUICK = '--quick' in sys.argv
CASES = []
for k in (8, 12, 16, 24, 32):
    for n in ((4096, 8192) if QUICK else (4096, 6000, 8192)):
        for m in (4096, 12000):
            for r, rt in ((0.126, 'sp'), (2.0, 'md')):
                CASES.append(('p-k%-2d-n%d-m%d-%s' % (k, n, m, rt), n, m, k, r, 0))
CASES.append(('p-k16-n8k-m12k-dn', 8192, 12000, 16, 30.0, 0))
CASES.append(('p-k16-n8k-m12k-ig', 8192, 12000, 16, 2.0, 1))
CASES.append(('p-k12-n8k-m12k-dn', 8192, 12000, 12, 30.0, 0))


def build_exe(pkg):
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in rs.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX: %s' % old[:50]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    for old, new in list(rs.INJ) + ANCHORS:
        assert core.count(old) == 1, '%s 命中 %d: %s' % (pkg, core.count(old), old[:70])
        core = core.replace(old, new)
    parts = ['// 自动生成（build/v2294_probe.py） pkg=%s' % pkg,
             '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
             rs.DECL, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
             '#define V2202_SHIM_INLINED 1', rs.SHIMBASE, rs.SHIMTXT, ABSSTUB,
             'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1', core,
             rs.RUNTIME, drv + rs.DUMP]
    tu = os.path.join(rs.OUTD, '_tu_%s_p4.cpp' % pkg)
    exe = os.path.join(rs.OUTD, '_%s_p4.exe' % pkg)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        errs = [l for l in ((p.stdout or '') + (p.stderr or '')).split('\n') if 'error:' in l]
        sys.stderr.write('\n'.join(errs[:12]) + '\n')
        raise SystemExit('编译失败')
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


def main():
    os.makedirs(rs.OUTD, exist_ok=True)
    exe = build_exe(PKG)
    print('编译 %s: OK  (%d 用例)' % (PKG, len(CASES)))
    bad = 0
    print('%-24s %-4s %-22s %-8s %-6s %s' % ('case', 'gold', '进臂(tag:hit/40)', 'Σnq', 'armWorth', '备注'))
    print('-' * 118)
    for name, n, m, k, r, ign in CASES:
        case = ab.case_of(name, n, m, 2, k, r, ign=bool(ign), dtype='f32',
                          seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                          nohit=False, same=False, bx=1, by=1, half=400)[1]
        out = os.path.join(rs.OUTD, 'p4_%s_b40.txt' % name)
        raw, err = ab.run(exe, case, out, 40, 0, 1, 0)
        if raw is None:
            bad += 1
            print('%-24s %-4s %s' % (name, 'CRASH', (err or '')[-120:]))
            continue
        ok, msg, det = rs.cmp_gold(raw, case)
        if ok is not True:
            bad += 1
        recs = RE_A.findall(err or '')
        agg = {}
        for tag, hit, bid, q0, q1, rn, rk, rm, aw in recs:
            e = agg.setdefault(tag, [0, 0, 0, aw])
            if int(hit) == 1:
                e[0] += 1
                e[1] += int(q1) - int(q0)
            else:
                e[2] += 1
            e[3] = aw
        parts = []
        for tag in ('SM', 'QC', 'UB', 'T4', 'GS', 'VG'):
            if tag in agg:
                e = agg[tag]
                parts.append('%s:%d/%d' % (tag, e[0], e[0] + e[2]))
        sumnq = sum(e[1] for e in agg.values())
        aw = agg.get('QC', [0, 0, 0, '-'])[3]
        print('%-24s %-4s %-22s %-8d %-6s %s' % (
            name, 'OK' if ok is True else 'BAD', ' '.join(parts) or '-', sumnq, aw,
            '' if ok is True else (det or msg)[:70]))
    print('-' * 118)
    print('RESULT: %s' % ('PASS' if bad == 0 else 'FAIL(%d)' % bad))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
