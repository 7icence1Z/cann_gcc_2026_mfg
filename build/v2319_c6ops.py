# -*- coding: utf-8 -*-
"""T105 · c6 结构成本归因（**op 计数 × 价格律**，本机拿不到时间的替代品）。

为什么需要：`Σqn/m` 实测 = **1.000**（查询归属无重复），所以 c6 的 6.12× 不在"重复"，
而在每查询/每格的**串行 op 数**。本机 shim 无时间，唯一可量的是**执行计数**：
`g_n_get/g_n_set`（UB 标量，7.4 cycle）、`g_n_get_gm`（GM 标量读，73）、`g_n_bar`（1.04）、
`g_n_dc/g_n_dcc`（DMA ~30）、`g_n_gmsk/g_n_gath/g_n_cmp`、`g_n_vec`（**桩里只有 12 个点自增，不完整**）。

价格律：OPLAW §2 ⇒ 向量 op `64.6 + 0.036·L`；UB 标量 7.4；GM 标量读 73；屏障 1.04；1.6 GHz。

用法：python -B build\\v2319_c6ops.py [包名]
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
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2318-best8-harvest'
OUT = os.path.join(ROOT, 'build', 'v2319_ops_out', PKG)
os.makedirs(OUT, exist_ok=True)

STAT = r'''
namespace { struct ShimStatDump { ~ShimStatDump() {
  fprintf(stderr, "@@N bar=%lld dc=%lld get=%lld set=%lld vec=%lld gath=%lld dcc=%lld "
                  "sf=%lld wait=%lld gm=%lld cmp=%lld gmsk=%lld cvi=%lld put=%lld\n",
          AscendC::g_n_bar, AscendC::g_n_dc, AscendC::g_n_get, AscendC::g_n_set,
          AscendC::g_n_vec, AscendC::g_n_gath, AscendC::g_n_dcc, AscendC::g_n_sf,
          AscendC::g_n_wait, AscendC::g_n_get_gm, AscendC::g_n_cmp, AscendC::g_n_gmsk,
          AscendC::g_n_cvi, AscendC::g_n_put);
} } g_shimStatDump; }
'''
RE_N = re.compile(r'@@N bar=(\d+) dc=(\d+) get=(\d+) set=(\d+) vec=(\d+) gath=(\d+) dcc=(\d+) '
                  r'sf=(\d+) wait=(\d+) gm=(\d+) cmp=(\d+) gmsk=(\d+) cvi=(\d+) put=(\d+)')
KEYS = ['bar', 'dc', 'get', 'set', 'vec', 'gath', 'dcc', 'sf', 'wait', 'gm', 'cmp', 'gmsk', 'cvi', 'put']
PRICE = {'bar': 1.04, 'dc': 30.0, 'get': 7.4, 'set': 7.4, 'vec': 64.6, 'gath': 64.6,
         'dcc': 30.0, 'sf': 1.04, 'wait': 1.04, 'gm': 73.0, 'cmp': 64.6, 'gmsk': 64.6,
         'cvi': 64.6, 'put': 30.0}

CASES = [
    ('c6_k17_n8192_m12288', 8192, 12288, 17, 0.126),
    ('c6_k17_n8192_m24576', 8192, 24576, 17, 0.126),
    ('c6_k31_n8192_m24576', 8192, 24576, 31, 0.126),
    ('c6_k17_n8192_m24576_r2', 8192, 24576, 17, 2.0),
]


def build_exe():
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in rs.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX %s' % old[:40]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp'))
    for old, new in rs.INJ:
        assert core.count(old) == 1, 'INJ %s' % old[:50]
        core = core.replace(old, new)
    parts = ['// autogen build/v2319_c6ops.py pkg=%s' % PKG,
             '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
             rs.DECL, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
             '#define V2202_SHIM_INLINED 1', rs.SHIMBASE, rs.SHIMTXT, STAT,
             'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1', core,
             rs.RUNTIME, drv + rs.DUMP]
    tu = os.path.join(OUT, '_tu.cpp')
    exe = os.path.join(OUT, '_probe.exe')
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        errs = [l for l in ((p.stdout or '') + (p.stderr or '')).split('\n') if 'error:' in l]
        sys.stderr.write('\n'.join(errs[:10]) + '\n')
        raise SystemExit('编译失败')
    return exe


def main():
    exe = build_exe()
    print('包=%s  编译 OK（bn=40）' % PKG)
    print('%-24s %-4s %-8s %s' % ('用例', 'gold', '总模型价', '逐项/查询'))
    for name, n, m, k, r in CASES:
        case = ab.case_of(name, n, m, 2, k, r, ign=False, dtype='f32',
                          seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 11,
                          nohit=False, same=False, bx=1, by=1, half=400)[1]
        out = os.path.join(OUT, 'x_%s.txt' % name)
        raw, err = ab.run(exe, case, out, 40)
        ok = rs.cmp_gold(raw, case)[0] if raw is not None else None
        mt = RE_N.search(err or '')
        if not mt:
            print('%-24s gold=%-4s  无计数行' % (name, 'OK' if ok else '?'))
            continue
        v = dict(zip(KEYS, (int(x) for x in mt.groups())))
        price = sum(v[k] * PRICE[k] for k in KEYS)
        per_q = {k: (float(v[k]) / m) for k in KEYS if v[k]}
        top = sorted(per_q.items(), key=lambda x: -x[1] * PRICE[x[0]])[:6]
        print('%-24s gold=%-4s %-8.0f %s' % (
            name, 'OK' if ok else ('BAD' if ok is False else '?'), price,
            ' '.join('%s=%.2f' % (k, q) for k, q in top)))
        print('%-24s   绝对值: %s' % ('', ' '.join('%s=%d' % (k, v[k]) for k in KEYS if v[k])))
    return 0


if __name__ == '__main__':
    sys.exit(main())
