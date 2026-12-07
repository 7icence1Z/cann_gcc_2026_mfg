# -*- coding: utf-8 -*-
"""v2289 新臂的 `bn=40` 兑现探针：`RadiusC6XStrip` 到底进没进、golden 是否逐字节一致。

锚点在调用点（`if (RadiusC6XStrip(a))`），插桩只**追加打印**、不改语义；
`INJ` 是 `run_suite` 的模块级可变量，落盘文件一个字节都不改。
在 v2283 那 50 条之外补 4 条本臂特有退化路径：`nq > 256`（整段回退全扫）、
n 很小、r 极小（候选空窗）、r 极大（窗内 > 2048 ⇒ 整桶回退全扫）。

用法：python -B build\v2289_armprobe.py
"""
import importlib.util
import io
import os
import re
import sys
import zlib

ROOT = r'D:\cann_gcc_2026_mfg'
os.chdir(ROOT)
PKG = 'v2289-c6-xstrip'
spec = importlib.util.spec_from_file_location('rs', os.path.join(ROOT, 'build', 'v2202_suite', 'run_suite.py'))
rs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rs)
ab = rs.ab

rs.INJ = list(rs.INJ)
rs.DECL = '#include <cstdio>\n' + rs.DECL

ANCHOR = 'if (RadiusC6XStrip(a)) { return true; }'
NEW = ('{ int _h = RadiusC6XStrip(a) ? 1 : 0; '
       'fprintf(stderr, "@@ARM bid=%d h=%d q0=%d q1=%d n=%d k=%d\\n", '
       '(int)a.bid, (int)_h, (int)a.q0, (int)a.q1, (int)a.n, (int)a.k); fflush(stderr); '
       'if (_h) { return true; } }')
rs.INJ.append((ANCHOR, NEW))

# 逐桶仪表（只在本探针里生效，落盘内核不改）：每个桶一行，报 cand/span/gn/nb。
XST_OLD = '        if (!cand) { span = pad64; }'
XST_NEW = ('        if (!cand) { span = pad64; }\n'
           '        fprintf(stderr, "@@XST usb=%d nb=%d gn=%d cand=%d span=%d\\n", '
           '(int)useB, (int)nb, (int)gn, (int)(cand ? 1 : 0), (int)span); fflush(stderr);')
rs.INJ.append((XST_OLD, XST_NEW))

RE_XST = re.compile(r'@@XST usb=(\d+) nb=(\d+) gn=(\d+) cand=(\d+) span=(\d+)')

RE_ARM = re.compile(r'@@ARM bid=(-?\d+) h=(\d) q0=(-?\d+) q1=(-?\d+) n=(\d+) k=(\d+)')

CASES = []
for k in (10, 12, 15, 16, 20, 28, 30, 31, 32, 64):
    for r in (0.126, 2.0):
        for ign in (0, 1):
            CASES.append(('arm-k%-2d-r%s-i%d' % (k, ('sp' if r < 1 else 'dn'), ign),
                          8192, 4096, k, r, ign))
CASES.append(('arm-k64-m4320', 8192, 4320, 64, 1.0, 0))
CASES.append(('arm-k32-m8192-n6k', 6144, 8192, 32, 1.0, 0))
# 非 64 倍数 n（尾部 pad 路径）
for k in (10, 15, 31):
    for n in (5000, 7777):
        CASES.append(('arm-k%-2d-n%d' % (k, n), n, 4096, k, 0.5, 0))
# 稠密 r=100 压测：窗内候选必 > 2048 ⇒ 整桶回退全扫
CASES.append(('arm-k64-r100n8k', 8192, 4096, 64, 100.0, 0))
CASES.append(('arm-k31-r100n5k', 5000, 4096, 31, 100.0, 1))
# 本臂特有退化：nq > 256（bn=40 ⇒ 12000/40 = 300 条/核）⇒ 分组整段关闭、逐查询全扫
CASES.append(('arm-k16-m12k', 8192, 12000, 16, 1.0, 0))
# n 小于一个块 / r 极小（空窗或个位数候选）
CASES.append(('arm-k8-n1024', 1024, 4096, 8, 0.126, 0))
CASES.append(('arm-k64-n600-r003', 600, 4096, 64, 0.03, 0))


ABSSTUB = '''
namespace AscendC {
template <typename T>
inline void Abs(LocalTensor<T> dst, const LocalTensor<T> &src, uint32_t count) {
    for (uint32_t i = 0; i < count; ++i) {
        const T v = src.GetValue(i);
        dst.SetValue(i, v < (T)0 ? (T)(-v) : v);
    }
}
// 消歧义：shim 同时有 by-value / const-ref 两个 DataCopy 模板 ⇒ 显式给 int32 UB->UB 一个非模板重载
inline void DataCopy(LocalTensor<int32_t> dst, const LocalTensor<int32_t> &src, uint32_t count) {
    for (uint32_t i = 0; i < count; ++i) { dst.SetValue(i, src.GetValue(i)); }
}
}
'''


def build_exe(pkg):
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in rs.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX: %s' % old[:50]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    for old, new in rs.INJ:
        assert core.count(old) == 1, 'INJ 命中 %d: %s' % (core.count(old), old[:60])
        core = core.replace(old, new)
    parts = ['// 自动生成（build/v2289_armprobe.py） pkg=%s' % pkg,
             '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
             rs.DECL, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
             '#define V2202_SHIM_INLINED 1', rs.SHIMBASE, rs.SHIMTXT, ABSSTUB,
             'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1', core,
             rs.RUNTIME, drv + rs.DUMP]
    tu = os.path.join(rs.OUTD, '_tu_%s_ap.cpp' % pkg)
    exe = os.path.join(rs.OUTD, '_%s_ap.exe' % pkg)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    import subprocess
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        errs = [l for l in ((p.stdout or '') + (p.stderr or '')).split('\n') if 'error:' in l]
        sys.stderr.write('\n'.join(errs[:10]) + '\n')
        raise SystemExit('编译失败')
    return exe


def main():
    os.makedirs(rs.OUTD, exist_ok=True)
    exe = build_exe(PKG)
    print('编译: OK')
    print('%-22s %-5s %-6s %-7s %-7s %-6s %-5s %s' %
          ('case', 'gold', '进臂核', 'Σnq', '报数核', '窗占比', '回退桶', '备注'))
    print('-' * 100)
    bad = 0
    for name, n, m, k, r, ign in CASES:
        case = ab.case_of(name, n, m, 2, k, r, ign=bool(ign), dtype='f32',
                          seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                          nohit=False, same=False, bx=1, by=1, half=400)[1]
        out = os.path.join(rs.OUTD, '%s_%s_b40.txt' % (PKG, name))
        raw, err = ab.run(exe, case, out, 40)
        if raw is None:
            print('%-22s CRASH %s' % (name, (err or '')[-140:]))
            bad += 1
            continue
        ok, msg, det = rs.cmp_gold(raw, case)
        arms = [tuple(int(x) for x in t) for t in RE_ARM.findall(err or '')]
        nh = sum(1 for t in arms if t[1] == 1)
        sumnq = sum(t[3] - t[2] for t in arms)
        xst = [tuple(int(x) for x in t) for t in RE_XST.findall(err or '')]
        frac, fb = 0.0, 0
        if xst:
            frac = sum(t[4] for t in xst) / float(len(xst) * n)
            fb = sum(1 for t in xst if t[3] == 0)
        note = '' if ok else (det or msg)[:70]
        if not ok:
            bad += 1
        print('%-22s %-5s %-6d %-7d %-7d %-6.3f %-5d %s' % (
            name, 'OK' if ok else 'DIFF', nh, sumnq, len(arms), frac, fb, note))
    print('-' * 100)
    print('RESULT: %s' % ('PASS' if bad == 0 else 'FAIL(%d)' % bad))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
