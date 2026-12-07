# -*- coding: utf-8 -*-
"""v2290 的 `bn=40` 兑现探针（判题拓扑）：`RadiusC6XStrip` 到不到、golden 是否逐字节一致、
分桶/建窗的 span 读数、以及**新的分批路径**是否真跑。

两列同源同驱动：
  col89 = `v2289-c6-xstrip`（T94 提交件，臂只挂在 `RadiusGlobalCSR` 里，且带 `if (a.probe) return false;`）
  col90 = `v2290-c6xst-cap4k`（根因修 + 双入口 + 分批 + cap 4096）

**关键：probe 一律传 1**，镜像判题机 `SetTiling` L6085 的 `probe = !gate322`（本探针用例全是
`bx=by=1` ⇒ gate322 恒 false ⇒ probe 恒 true）。旧探针传 0 是本仓最大的盲点：
**臂里 `if (a.probe) { return false; }` 在真机上恒真 ⇒ col89 进臂核应为 0**，
而 col90 删掉那道门 ⇒ 应 40/40。这就是三连平发的机制级证据。

判据（预登记）：
  ① col89：进臂核 = 0（臂在真机参数下是死码），golden 全 OK（回退链正确）；
  ② col90：进臂核 = 40/40，golden 全 OK，`Σnq == m`；
  ③ `nq=410 / 820` 两条大 m 用例上 col90 必须 `nb>=2`（批次）且 golden OK。

用法：python -B build\v2290_armprobe.py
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

P89 = 'v2289-c6-xstrip'
P90 = 'v2290-c6xst-cap4k'

rs.INJ = list(rs.INJ)
rs.DECL = '#include <cstdio>\n' + rs.DECL

# 入口①：CSR 调用点（两列都有）
A_CSR89 = '        if (RadiusC6XStrip(a)) { return true; }'
N_CSR89 = ('        { const int _h = RadiusC6XStrip(a) ? 1 : 0; '
           'fprintf(stderr, "@@ARM s=C bid=%d h=%d q0=%d q1=%d n=%d k=%d probe=%d\\n", '
           '(int)a.bid, _h, (int)a.q0, (int)a.q1, (int)a.n, (int)a.k, (int)a.probe); '
           'fflush(stderr); if (_h) { return true; } }')
A_CSR90 = '        if (RadiusC6XStrip(a, cq0, cq1)) { return true; }'
N_CSR90 = ('        { const int _h = RadiusC6XStrip(a, cq0, cq1) ? 1 : 0; '
           'fprintf(stderr, "@@ARM s=C bid=%d h=%d q0=%d q1=%d n=%d k=%d probe=%d\\n", '
           '(int)a.bid, _h, (int)cq0, (int)cq1, (int)a.n, (int)a.k, (int)a.probe); '
           'fflush(stderr); if (_h) { return true; } }')
# 入口②：RunRange 顶部（只有 col90 有）
A_RR = '        if (RadiusC6XStrip(a, qs0, qs1)) { return; }'
N_RR = ('        { const int _h = RadiusC6XStrip(a, qs0, qs1) ? 1 : 0; '
        'fprintf(stderr, "@@ARM s=R bid=%d h=%d q0=%d q1=%d n=%d k=%d probe=%d\\n", '
        '(int)a.bid, _h, (int)qs0, (int)qs1, (int)a.n, (int)a.k, (int)a.probe); '
        'fflush(stderr); if (_h) { return; } }')
# 逐桶仪表（两列同锚点）：usb=useB, nb=桶数, gn=本桶查询数, cand=1 表示建窗可用, span=实扫 lane 数
A_XST = '        if (!cand) { span = pad64; }'
N_XST = ('        if (!cand) { span = pad64; }\n'
         '        fprintf(stderr, "@@XST usb=%d nb=%d gn=%d cand=%d span=%d\\n", '
         '(int)useB, (int)nb, (int)gn, (int)(cand ? 1 : 0), (int)span); fflush(stderr);')

RE_ARM = re.compile(r'@@ARM s=(\w) bid=(-?\d+) h=(\d) q0=(-?\d+) q1=(-?\d+) n=(\d+) k=(\d+) probe=(\d+)')
RE_XST = re.compile(r'@@XST usb=(\d+) nb=(\d+) gn=(\d+) cand=(\d+) span=(\d+)')

CASES = []
for k in (10, 12, 15, 16, 20, 28, 30, 31, 32, 64):
    for r in (0.126, 2.0):
        for ign in (0, 1):
            CASES.append(('arm-k%-2d-r%s-i%d' % (k, ('sp' if r < 1 else 'dn'), ign),
                          8192, 4096, k, r, ign))
CASES.append(('arm-k64-m4320', 8192, 4320, 64, 1.0, 0))
CASES.append(('arm-k32-m8192-n6k', 6144, 8192, 32, 1.0, 0))
for k in (10, 15, 31):
    for n in (5000, 7777):
        CASES.append(('arm-k%-2d-n%d' % (k, n), n, 4096, k, 0.5, 0))
CASES.append(('arm-k64-r100n8k', 8192, 4096, 64, 100.0, 0))
CASES.append(('arm-k31-r100n5k', 5000, 4096, 31, 100.0, 1))
CASES.append(('arm-k16-m12k', 8192, 12000, 16, 1.0, 0))     # nq = 300 > 256（旧门直接关掉）
CASES.append(('arm-k8-n1024', 1024, 4096, 8, 0.126, 0))
CASES.append(('arm-k64-n600-r003', 600, 4096, 64, 0.03, 0))
# cap 4096 那四档（窗 ≈ 0.34n / 0.47n / 0.85n / 0.42n）
CASES.append(('cap-k31-r100-n8k', 8192, 4096, 31, 100.0, 0))
CASES.append(('cap-k31-r150-n8k', 8192, 4096, 31, 150.0, 0))
CASES.append(('cap-k31-r300-n8k', 8192, 4096, 31, 300.0, 0))
CASES.append(('cap-k63-r120-n6k', 6144, 4096, 63, 120.0, 0))
# ★ lead 指定的两条大 nq（bn=40 ⇒ nq = m/40 = 410 / 820）
CASES.append(('bignq-m16k-n4k-k8', 4096, 16384, 8, 1.0, 0))
CASES.append(('bignq-m32k-n4k-k8', 4096, 32768, 8, 1.0, 0))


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


def build_exe(pkg, anchors):
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in rs.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX: %s' % old[:50]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    for old, new in list(rs.INJ) + anchors:
        assert core.count(old) == 1, '%s INJ 命中 %d: %s' % (pkg, core.count(old), old[:60])
        core = core.replace(old, new)
    parts = ['// 自动生成（build/v2290_armprobe.py） pkg=%s' % pkg,
             '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
             rs.DECL, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
             '#define V2202_SHIM_INLINED 1', rs.SHIMBASE, rs.SHIMTXT, ABSSTUB,
             'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1', core,
             rs.RUNTIME, drv + rs.DUMP]
    tu = os.path.join(rs.OUTD, '_tu_%s_ap.cpp' % pkg)
    exe = os.path.join(rs.OUTD, '_%s_ap.exe' % pkg)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        errs = [l for l in ((p.stdout or '') + (p.stderr or '')).split('\n') if 'error:' in l]
        sys.stderr.write('\n'.join(errs[:10]) + '\n')
        raise SystemExit('编译失败: %s' % pkg)
    return exe


def run_all(exe, tag):
    res = {}
    for name, n, m, k, r, ign in CASES:
        case = ab.case_of(name, n, m, 2, k, r, ign=bool(ign), dtype='f32',
                          seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                          nohit=False, same=False, bx=1, by=1, half=400)[1]
        out = os.path.join(rs.OUTD, '%s_%s_b40.txt' % (tag, name))
        # probe=1 镜像判题机（SetTiling L6085：!seg ⇒ probe = true）
        raw, err = ab.run(exe, case, out, 40, 0, 1, 0)
        if raw is None:
            res[name] = ('CRASH', (err or '')[-140:])
            continue
        ok, msg, det = rs.cmp_gold(raw, case)
        arms = [tuple(t) for t in RE_ARM.findall(err or '')]
        xst = [tuple(int(x) for x in t) for t in RE_XST.findall(err or '')]
        nh = sum(1 for t in arms if t[2] == '1')
        sumnq = sum(int(t[4]) - int(t[3]) for t in arms if t[2] == '1')
        siteR = sum(1 for t in arms if t[0] == 'R')
        siteC = sum(1 for t in arms if t[0] == 'C')
        nb = max([t[1] for t in xst], default=-1)
        usb = sum(1 for t in xst if t[0] == 1)
        span = (sum(t[4] for t in xst) / float(len(xst))) if xst else -1.0
        fb = sum(1 for t in xst if t[3] == 0)
        res[name] = (ok, nh, sumnq, len(arms), siteC, siteR, nb, usb, span, fb, len(xst),
                     ('' if ok else (det or msg)[:60]))
    return res


def main():
    os.makedirs(rs.OUTD, exist_ok=True)
    e89 = build_exe(P89, [(A_CSR89, N_CSR89), (A_XST, N_XST)])
    print('编译 v2289: OK')
    e90 = build_exe(P90, [(A_CSR90, N_CSR90), (A_RR, N_RR), (A_XST, N_XST)])
    print('编译 v2290: OK')
    r89 = run_all(e89, P89)
    r90 = run_all(e90, P90)
    print('%-22s %-5s %-5s %-7s %-7s %-6s %-4s %-4s %-6s %-6s %s' % (
        'case', 'g89', 'g90', '进臂89/90', 'Σnq90', '入口R/C', 'nb', '桶', 'span90', '回退', '备注'))
    print('-' * 118)
    bad = 0
    for name, n, m, k, r, ign in CASES:
        a = r89[name]
        b = r90[name]
        if a[0] is not True or b[0] is not True:
            bad += 1
        print('%-22s %-5s %-5s %-7s %-7d %-6s %-4d %-4d %-6.0f %-6d %s' % (
            name, 'OK' if a[0] is True else 'BAD', 'OK' if b[0] is True else 'BAD',
            '%d/%d' % (a[1], b[1]), b[2], '%d/%d' % (b[5], b[4]), b[6], b[7], b[8],
            b[9], (b[11] + (' |89:' + str(a[11]) if a[11] else ''))))
    print('-' * 118)
    print('RESULT: %s' % ('PASS' if bad == 0 else 'FAIL(%d)' % bad))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
