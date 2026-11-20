# -*- coding: utf-8 -*-
# =====================================================================
# [gridbail] v339「网格收益两道门」的本地对拍 + 门计数（纯 CPU 语义模拟）
#
# 三列同 TU 形态分别编译，喂同一批用例、同一套 RadiusCoreArgs：
#   base = v325-multiplex 的 [CORE-BEGIN..CORE-END] 原样，**不给** RADIUS_HAVE_VEC
#          ⇒ v325 出厂标量路径。**唯一 oracle。**
#   v332 = 现役最好包（第 144 炮），有 1/4 退化门、没有摊薄门。
#   v339 = 本发：门 1 摊薄（qpc < GRID_MINQ ⇒ 交回全扫）+ 门 2 剪枝自检（cand/full > 0.5 ⇒ 交回）。
#
# 两处与真机对齐的口径：
#   ① 驱动里 `a.nc = bn`（真机是 Process() 里 `args_.nc = bn`，bn = GetBlockNum()）。
#      再做一轮 `nc = 1`（= ab.py 的老口径），用来保住"网格真跑"的覆盖面。
#   ② 同一个用例在 `nc=1`（网格开）与 `nc=bn`（可能被摊薄门关掉）下的输出**必须逐字节相同**
#      ⇒ 这条直接验证"退回 RadiusVecGateScan 全扫"这条路是对的（不只看 oracle）。
#
# 用法：python -B build/research/gridbail/gv.py
# =====================================================================
import importlib.util
import io
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
GXX = r'C:\mingw64\bin\g++.exe'
SHIM = os.path.join(ROOT, 'build', 'research', 'fp16gate', 'shim_fp16.h')
DRV = os.path.join(ROOT, 'build', 'research', 'fp16gate', 'sim_driver.cpp')
OUTD = os.path.join(HERE, '_out')

PKGS = {
    'base': (os.path.join(ROOT, 'ops', 'radius', 'v325-multiplex', 'op_kernel', 'radius.cpp'), False),
    'v332': (os.path.join(ROOT, 'ops', 'radius', 'v332-gridtile-fp32', 'op_kernel', 'radius.cpp'), True),
    'v339': (os.path.join(ROOT, 'ops', 'radius', 'v339-gridbail', 'op_kernel', 'radius.cpp'), True),
}


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


AB = _load(os.path.join(ROOT, 'build', 'research', 'gridtile', 'ab.py'), 'ab_gridtile')
SIM = AB.SIM
REF = AB.REF

# ---- 驱动补丁：把核数灌进 RadiusCoreArgs.nc（真机由 Process() 灌）----
DRV_SIG_OLD = ('static void run_one(CaseIn &c, std::vector<int64_t> &out, int64_t bn, int64_t qblk,\n'
               '                    int64_t probe, int64_t bhead) {')
DRV_SIG_NEW = ('static void run_one(CaseIn &c, std::vector<int64_t> &out, int64_t bn, int64_t qblk,\n'
               '                    int64_t probe, int64_t bhead, int64_t nc) {')
DRV_SET_OLD = '        a.qblk = qblk;                         // host 下发的分块宽度（0 = 逐查询扫描）'
DRV_SET_NEW = (DRV_SET_OLD + '\n'
               '        a.nc = (nc > 0) ? nc : bn;              // [gv] 真机 = Process() 的 args_.nc = bn')
DRV_ARG_OLD = '    int64_t bhead = (argc > 7) ? atoll(argv[7]) : 0;'
DRV_ARG_NEW = (DRV_ARG_OLD + '\n'
               '    int64_t nc    = (argc > 8) ? atoll(argv[8]) : 0;')
DRV_CALLS = [('run_one<3, true>(c, out, bn, qblk, probe, bhead)', 'run_one<3, true>(c, out, bn, qblk, probe, bhead, nc)'),
             ('run_one<3, false>(c, out, bn, qblk, probe, bhead)', 'run_one<3, false>(c, out, bn, qblk, probe, bhead, nc)'),
             ('run_one<2, true>(c, out, bn, qblk, probe, bhead)', 'run_one<2, true>(c, out, bn, qblk, probe, bhead, nc)'),
             ('run_one<2, false>(c, out, bn, qblk, probe, bhead)', 'run_one<2, false>(c, out, bn, qblk, probe, bhead, nc)')]

# ---- 门计数插桩（只加计数，不改控制流）----
COUNTERS = ('static long g_namort=0, g_nprune=0, g_nok=0;\n'
            'static long long g_qpc=-1, g_cand=-1, g_full=-1;\n')
PATCHES = [
    # 门 1
    ('    if (qpc < GRID_MINQ) { return false; }',
     '    if (qpc < GRID_MINQ) { ++g_namort; g_qpc = qpc; return false; }'),
    # 门 2（记录 cand/full，仅本地观测；真机上不做这件事）
    ('                const int64_t full = nqq * NB;          // 全扫基准',
     '                const int64_t full = nqq * NB;          // 全扫基准\n'
     '                g_cand = (long long)cand; g_full = (long long)full;'),
    ('                if (nqq > 0 && cand * 100 > full * GRID_PRUNE_MAX_PCT) {   // 候选率 > 0.50',
     '                if (nqq > 0 && cand * 100 > full * GRID_PRUNE_MAX_PCT) { ++g_nprune;'),
    # 网格真的跑完
    ('if (RadiusGridScan<DD>(a, qs0, qs1, a0, b0, a1, b1)) { return; }',
     'if (RadiusGridScan<DD>(a, qs0, qs1, a0, b0, a1, b1)) { ++g_nok; return; }'),
]
DRV_ANCHOR = '    // 门控统计打到 stderr'
DRV_PRINT = ('    fprintf(stderr, "GATES amort=%ld prune=%ld ok=%ld qpc=%lld cand=%lld full=%lld\\n",\n'
             '            g_namort, g_nprune, g_nok, g_qpc, g_cand, g_full);\n')


def compose(core, tag, instrument=False, define_vec=True):
    if instrument:
        for a, b in PATCHES:
            if core.count(a) != 1:
                sys.exit('ABORT: 桩点不是唯一命中（%d 次）: %r' % (core.count(a), a[:70]))
            core = core.replace(a, b)
    has_nc = ('int64_t nc = 1;' in core)      # 只有 v339 的结构体有 nc 字段
    with io.open(SHIM, 'r', encoding='utf-8') as f:
        shim = f.read()
    with io.open(DRV, 'r', encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    fixed = [(DRV_SIG_OLD, DRV_SIG_NEW), (DRV_ARG_OLD, DRV_ARG_NEW)] + DRV_CALLS
    if has_nc:
        fixed.insert(1, (DRV_SET_OLD, DRV_SET_NEW))
    for a, b in fixed:
        if drv.count(a) != 1:
            sys.exit('ABORT: 驱动桩点不是唯一命中（%d 次）: %r' % (drv.count(a), a[:70]))
        drv = drv.replace(a, b)
    if instrument:
        if drv.count(DRV_ANCHOR) != 1:
            sys.exit('ABORT: 驱动打印桩点不唯一')
        drv = drv.replace(DRV_ANCHOR, DRV_PRINT + DRV_ANCHOR)
    parts = [
        '// 自动生成，勿手改（build/research/gridbail/gv.py） tag=%s' % tag,
        SIM.PRELUDE, SIM.HELPER, SIM.HALF_REF, shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if define_vec else '// 基线：不给 RADIUS_HAVE_VEC',
        COUNTERS if instrument else '',
        core, drv,
    ]
    tu = os.path.join(HERE, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(HERE, '_%s.exe' % tag)
    p = subprocess.run([GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        sys.exit('编译失败: %s' % tag)
    return exe


def run(exe, casepath, out, bn, qblk, nc=0):
    p = subprocess.run([exe, casepath, out, '0', str(bn), str(qblk), '0', '0', str(nc)],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    gates = None
    for line in (p.stderr or '').split('\n'):
        if line.startswith('GATES '):
            gates = {}
            for kv in line.split()[1:]:
                k, v = kv.split('=')
                gates[k] = int(v)
    if p.returncode != 0:
        return None, gates, (p.stderr or p.stdout or '').strip()
    with io.open(out, 'rb') as f:
        return f.read(), gates, ''


CFGS = [(1, 0), (7, 0), (40, 4)]


def main():
    os.makedirs(OUTD, exist_ok=True)
    exes = {}
    for tag, (path, dv) in PKGS.items():
        exes[tag] = compose(SIM.extract_core(path), 'gv_' + tag, define_vec=dv)
    exes['g339'] = compose(SIM.extract_core(PKGS['v339'][0]), 'gv_g339', instrument=True)

    cases = AB.case_list()
    casepath = os.path.join(HERE, '_case.txt')
    rows = []
    bad = []
    band = {'<0.25': 0, '0.25..0.50': 0, '>0.50': 0}
    for name, case in cases:
        REF.dump_case(case, casepath)
        m = int(case.y.shape[0])
        for (bn, qblk) in CFGS:
            o = {}
            for tag in ('base', 'v332', 'v339'):
                f = os.path.join(OUTD, '%s.%s.bn%d.q%d.txt' % (name, tag, bn, qblk))
                d, _, e = run(exes[tag], casepath, f, bn, qblk, 0)
                o[tag] = (d, e)
            fi = os.path.join(OUTD, '%s.g339.bn%d.q%d.txt' % (name, bn, qblk))
            di, g, ei = run(exes['g339'], casepath, fi, bn, qblk, 0)
            f1 = os.path.join(OUTD, '%s.g339nc1.bn%d.q%d.txt' % (name, bn, qblk))
            d1, g1, e1 = run(exes['g339'], casepath, f1, bn, qblk, 1)
            if o['base'][0] is None:
                bad.append('%s bn=%d q=%d: BASE-ERR %s' % (name, bn, qblk, o['base'][1][:60]))
                continue
            for tag in ('v332', 'v339', 'g339', 'g339nc1'):
                dd = di if tag == 'g339' else (d1 if tag == 'g339nc1' else o[tag][0])
                if dd is None:
                    bad.append('%s bn=%d q=%d: %s RUN-ERR %s' % (name, bn, qblk, tag,
                                                                 (ei if tag.startswith('g339') else o[tag][1])[:60]))
                    continue
                if dd != o['base'][0]:
                    nd = sum(1 for x, y in zip(dd.split(), o['base'][0].split()) if x != y)
                    bad.append('%s bn=%d q=%d: %s DIFF %d' % (name, bn, qblk, tag, nd))
            # 退回路径的等价性：nc=1（网格开） vs nc=bn（可能被摊薄门关掉）
            if di is not None and d1 is not None and di != d1:
                bad.append('%s bn=%d q=%d: 网格开/关输出不同' % (name, bn, qblk))
            ratio = ''
            if g and g.get('full', -1) > 0:
                r = g['cand'] / float(g['full'])
                ratio = '%.3f' % r
                if r < 0.25:
                    band['<0.25'] += 1
                elif r <= 0.50:
                    band['0.25..0.50'] += 1
                else:
                    band['>0.50'] += 1
            rows.append((name, m, bn, qblk,
                         '%d/%d/%d' % (g.get('amort', 0), g.get('prune', 0), g.get('ok', 0)) if g else '-',
                         g.get('qpc', -1) if g else -1, ratio,
                         '开→%s' % ('网格' if (g1 and g1.get('ok', 0)) else ('退化' if (g1 and g1.get('prune', 0)) else '老路'))
                         if g1 else '-'))

    lines = []
    lines.append('=' * 108)
    lines.append('[gridbail] v339 两道门 · 逐字节对拍（oracle = v325-multiplex 标量路径）+ 门计数')
    lines.append('=' * 108)
    lines.append('%-24s %6s %3s %4s %9s %5s %7s %10s' %
                 ('case', 'm', 'bn', 'qblk', 'am/pr/ok', 'qpc', 'cand/fl', 'nc=1时落哪'))
    lines.append('-' * 108)
    for r in rows:
        lines.append('%-24s %6d %3d %4d %9s %5s %7s %10s' % r)
    lines.append('-' * 108)
    lines.append('本地 cand/full 分档（仅供参考：真机上这个比值不可观测，见 NOTES §12.4）：' +
                 ' <0.25: %d 行 · 0.25..0.50: %d 行 · >0.50: %d 行' % (band['<0.25'], band['0.25..0.50'], band['>0.50']))
    lines.append('反例 = %d' % len(bad))
    for b in bad:
        lines.append('  !! ' + b)
    txt = '\n'.join(lines) + '\n'
    print(txt)
    with io.open(os.path.join(HERE, 'GATE_LOCAL.txt'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(txt)
    ok = (not bad) and len(rows) >= 70
    print('RESULT: %s' % ('PASS' if ok else 'FAIL'))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
