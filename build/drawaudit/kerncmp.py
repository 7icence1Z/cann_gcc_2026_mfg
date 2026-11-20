# -*- coding: utf-8 -*-
"""真 kernel（抽取的 CORE 段）对拍：编译一次 -> 逐用例跑 -> 与 radius_ref.golden 逐元素比。

为什么不用 tools/radius_hostsim.py --io-case：它每次调用都重新 g++ 编译，
并且固定写 build/radius_io.cpp + build/radius_io.exe（纪律 8.3 的"固定临时文件名"陷阱）。
这里把生成源码的 md5 嵌进 exe 名，编译产物落在 build/drawaudit/work/ 下，可复用。

用法：
  python build/drawaudit/kerncmp.py --validate          # 与 hostsim --io-case 逐字节对齐（3 条）
  python build/drawaudit/kerncmp.py --rzero              # r==0 的全部非退化用例
  python build/drawaudit/kerncmp.py --probes             # 构造探针
"""
import argparse
import hashlib
import importlib.util
import io
import os
import subprocess
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import caselib as CL                                               # noqa: E402

REF = os.path.join(ROOT, 'tools', 'radius_ref.py')
HOSTSIM = os.path.join(ROOT, 'tools', 'radius_hostsim.py')
WORK = os.path.join(ROOT, 'build', 'drawaudit', 'work')
OUTF = os.path.join(ROOT, 'build', 'drawaudit', 'kerncmp_out.txt')

CORPORA = {
    'old519': os.path.join(ROOT, 'build', 'check_v211', 'cases'),
    'pairwise178': os.path.join(ROOT, 'build', 'covermatrix', 'cases'),
    'full1800': os.path.join(ROOT, 'build', 'covermatrix', 'cases_full'),
}

KERNELS = {
    'v218-wrapscan': os.path.join(ROOT, 'ops', 'radius', 'v218-wrapscan', 'op_kernel', 'radius.cpp'),
    'v245-strictlt': os.path.join(ROOT, 'ops', 'radius', 'v245-strictlt', 'op_kernel', 'radius.cpp'),
    'v262-q2rep': os.path.join(ROOT, 'ops', 'radius', 'v262-q2rep', 'op_kernel', 'radius.cpp'),
    'v247-onecore': os.path.join(ROOT, 'ops', 'radius', 'v247-onecore', 'op_kernel', 'radius.cpp'),
    'v202-faithful': os.path.join(ROOT, 'ops', 'radius', 'v202-faithful', 'op_kernel', 'radius.cpp'),
    'v253-gexcl': os.path.join(ROOT, 'ops', 'radius', 'v253-gexcl', 'op_kernel', 'radius.cpp'),
}

lines = []


def P(s):
    lines.append(s)
    print(s)


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


R = load_module('radius_ref_da', REF)
HS = load_module('radius_hostsim_da', HOSTSIM)


def build(kernel_path, tag):
    """返回 exe 路径。源码 md5 进文件名 => 不同 kernel 不会串味。"""
    core = HS.extract_core(os.path.abspath(kernel_path))
    drv = (HS.DRIVER
           .replace('__G_SEG__', '1')
           .replace('__G_POLICY__', '0')          # spec：批内闭窗 + ign 剔除
           .replace('__G_CAPR__', '456')
           .replace('__SEG_ASSIGN__', 'a.seg = c.ign;'))   # 与 --seg 相同；IO 模式再覆盖
    cut = drv.index('int main(')
    src = HS.PRELUDE + HS.HELPER + HS.HALF_REF + core + drv[:cut] + HS.IO_MAIN
    h = hashlib.md5(src.encode('utf-8')).hexdigest()[:10]
    base = os.path.join(WORK, 'kc_%s_%s' % (tag.replace('-', ''), h))
    srcp, exe = base + '.cpp', base + '.exe'
    if not os.path.exists(exe):
        with io.open(srcp, 'w', encoding='utf-8', newline='\n') as f:
            f.write(src)
        cmd = ['g++', '-O1', '-std=c++17', '-w', '-DRADIUS_IOMODE', '-o', exe, srcp]
        p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
        if p.returncode != 0:
            P('  !! 编译失败 %s\n%s' % (tag, (p.stderr or '')[:3000]))
            return None, h
    return exe, h


def parse_out(path, m, k):
    txt = io.open(path, encoding='utf-8', newline='').read().split('\n')
    E = int(txt[0])
    row0 = [int(v) for v in txt[1].split()]
    row1 = [int(v) for v in txt[2].split()]
    assert E == m * k and len(row0) == E and len(row1) == E, (E, m, k, len(row0))
    return np.array([row0, row1], dtype=np.int64)


def run_kernel(exe, casefile, m, k, bn=1):
    outp = os.path.join(WORK, '_kc_out.txt')
    if os.path.exists(outp):
        os.remove(outp)
    p = subprocess.run([exe, os.path.abspath(casefile), outp, str(bn)],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if not os.path.exists(outp):
        return None, p
    return parse_out(outp, m, k), p


def cmp_to_golden(got, want):
    ns = int(((got[0] != want[0]) | (got[1] != want[1])).sum())
    ne = int((got != want).sum())
    return ns, ne


def validate():
    P('=== [V] 与 tools/radius_hostsim.py --io-case 逐字节对齐（证明自建 harness 没走样）')
    ok = True
    tests = [
        ('pairwise178', 'case0001.txt'),
        ('pairwise178', 'case0100.txt'),
        ('full1800', 'case0002.txt'),
    ]
    exe, h = build(KERNELS['v262-q2rep'], 'v262-q2rep')
    P('  v262-q2rep 源码 md5(前10)=%s  exe=%s' % (h, os.path.basename(exe)))
    for corp, fn in tests:
        path = os.path.join(CORPORA[corp], fn)
        case, meta = CL.load(path)
        mine = os.path.join(WORK, '_kc_mine.txt')
        rio = os.path.join(WORK, '_kc_hostsim.txt')
        p = subprocess.run([exe, os.path.abspath(path), mine, '3'],
                           capture_output=True, text=True, encoding='utf-8', errors='replace')
        p2 = subprocess.run([sys.executable, HOSTSIM, '--io-case', path, '--io-out', rio,
                             '--io-bn', '3', '--seg', '--kernel', KERNELS['v262-q2rep']],
                            capture_output=True, text=True, encoding='utf-8', errors='replace')
        if p.returncode != 0 or p2.returncode != 0:
            P('  !! %s/%s 运行失败 rc=%d/%d' % (corp, fn, p.returncode, p2.returncode))
            ok = False
            continue
        a = io.open(mine, encoding='utf-8', newline='').read()
        b = io.open(rio, encoding='utf-8', newline='').read()
        same = (a.split() == b.split())
        P('  %s/%s bn=3 : 与 hostsim 输出 token 全等 = %s (N=%d M=%d K=%d)'
          % (corp, fn, same, meta['n'], meta['m'], meta['k']))
        ok = ok and same
    P('  结论: %s' % ('自建 harness ≡ hostsim IO 模式' if ok else '不一致 —— 自建 harness 不可用'))
    return ok


def rzero():
    P('')
    P('=== [R] r == 0 的全部非退化用例：真 kernel vs golden（golden 早退 => 全 (-1,-1)）')
    for kname in ('v262-q2rep', 'v247-onecore'):
        exe, h = build(KERNELS[kname], kname)
        if exe is None:
            continue
        P('  -- %s (md5 %s)' % (kname, h))
        for corp in ('old519', 'pairwise178', 'full1800'):
            tot = diff = 0
            slots = elems = 0
            bad = []
            for fn in CL.list_cases(CORPORA[corp]):
                path = os.path.join(CORPORA[corp], fn)
                case, meta = CL.load(path)
                if meta['degenerate'] or not (float(case.r) == 0.0):
                    continue
                tot += 1
                want = R.golden(case, 'closed-attr-global-scan')
                got, p = run_kernel(exe, path, meta['m'], meta['k'], bn=1)
                if got is None:
                    P('     !! %s 无输出 rc=%d' % (fn, p.returncode))
                    continue
                ns, ne = cmp_to_golden(got, want)
                if ns or ne:
                    diff += 1
                    slots += ns
                    elems += ne
                    if len(bad) < 5:
                        bad.append(fn)
            P('     %-12s r==0 用例 %4d 条 : 与 golden 不一致 %d 条（槽 %d / 元素 %d）%s'
              % (corp, tot, diff, slots, elems, ('  例: ' + ','.join(bad)) if bad else ''))


def probes():
    P('')
    P('=== [P] 构造探针：真 kernel vs golden')
    tiny = [('probe_tinyr_shift0_ign0.txt', 'r=1e-30 同点 (ign=0)'),
            ('probe_tinyr_shift1_ign1.txt', 'r=1e-30 错位 (ign=1)'),
            ('probe_samepoints_pxne.py.txt', '同点集不同批切法 (bx=2 by=2, px!=py)'),
            ('probe_samepoints_gencase.txt', '对照：gen_case(same_points=True)')]
    cells = {
        'spec': 'closed-attr-global-scan',
        'loc': 'closed-attrlocal-global-scan',
    }
    for kname in ('v262-q2rep', 'v202-faithful', 'v253-gexcl'):
        exe, h = build(KERNELS[kname], kname)
        if exe is None:
            continue
        P('  -- %s (md5 %s)' % (kname, h))
        for fn, desc in tiny:
            path = os.path.join(WORK, fn)
            if not os.path.exists(path):
                P('     %-34s 缺失' % fn)
                continue
            case, meta = CL.load(path)
            got, p = run_kernel(exe, path, meta['m'], meta['k'], bn=1)
            if got is None:
                P('     %-34s 无输出 rc=%d' % (fn, p.returncode))
                continue
            row = []
            for key, cell in cells.items():
                want = R.golden(case, cell)
                ns, ne = cmp_to_golden(got, want)
                row.append('%s: 槽%d/元素%d' % (key, ns, ne))
            filled_g = int((R.golden(case, 'closed-attr-global-scan')[0] >= 0).sum())
            filled_k = int((got[0] >= 0).sum())
            P('     %-34s %-42s golden填充=%d kernel填充=%d  %s'
              % (fn, desc, filled_g, filled_k, '  '.join(row)))


def load_index(dirpath):
    """{casefile: sat 类别} —— 类别从 index.tsv 的 tag 串判定（与 audit.py 同口径）。"""
    idx = os.path.join(dirpath, 'index.tsv')
    out = {}
    if not os.path.exists(idx):
        return out
    txt = io.open(idx, encoding='utf-8-sig', newline='').read().split('\n')
    for ln in txt:
        if not ln.strip() or ln.startswith('#'):
            continue
        f = ln.split('\t')
        if len(f) < 3:
            continue
        tag = f[1]
        sat = 'other'
        if '_edge_' in tag or tag.endswith('_edge'):
            sat = 'edge'
        elif '_sparse_' in tag:
            sat = 'sparse'
        elif '_sat_' in tag or tag.endswith('_sat'):
            sat = 'sat'
        out['case%04d.txt' % int(f[0])] = sat
    return out


def band():
    """[边界] v218(<=) vs v245(<)：同一底座、唯一变量 = 5 处比较符。

    这是本题唯一可以用真 kernel 直接测的"d2 == r*r 贴边"实验：
    两边都用 kernel 自己的 float32 累加（4 点展开 + 标量尾，顺序固定），
    所以它测的是"kernel 看到的 d2"上的贴边，而不是 numpy 累加出来的 d2。
    """
    P('')
    P('=== [B] d2 <= r*r  vs  d2 < r*r：真 kernel 单变量（v218-vs-v245，只差 5 处比较符）')
    exe1, h1 = build(KERNELS['v218-wrapscan'], 'v218-wrapscan')
    exe2, h2 = build(KERNELS['v245-strictlt'], 'v245-strictlt')
    if exe1 is None or exe2 is None:
        return
    P('  v218-wrapscan md5(源码)=%s   v245-strictlt md5(源码)=%s' % (h1, h2))
    for corp in ('old519', 'pairwise178', 'full1800'):
        cls = {}
        idx = load_index(CORPORA[corp])
        for fn in CL.list_cases(CORPORA[corp]):
            path = os.path.join(CORPORA[corp], fn)
            case, meta = CL.load(path)
            if meta['degenerate'] or not (float(case.r) > 0.0):
                continue
            g1, p1 = run_kernel(exe1, path, meta['m'], meta['k'], bn=1)
            g2, p2 = run_kernel(exe2, path, meta['m'], meta['k'], bn=1)
            if g1 is None or g2 is None:
                P('    !! %s 无输出' % fn)
                continue
            ns, ne = cmp_to_golden(g1, g2)
            tag = idx.get(fn, 'other') if idx else 'old'
            d = cls.setdefault(tag, dict(cases=0, slots=0, elems=0, diffcases=0, E=0))
            d['cases'] += 1
            d['E'] += meta['m'] * meta['k']
            d['slots'] += ns
            d['elems'] += ne
            if ns or ne:
                d['diffcases'] += 1
        for tag in sorted(cls):
            d = cls[tag]
            P('     %-10s %-8s r>0 非退化 %4d 条 E=%8d : 输出不同 %d 条，槽 %d (%.4f%% of E)，元素 %d'
              % (corp, '[' + tag + ']', d['cases'], d['E'], d['diffcases'],
                 d['slots'], 100.0 * d['slots'] / max(1, d['E']), d['elems']))


def tiny():
    """r > 0 但 r*r == 0（1e-30 一类）：golden 门控 r>0，我们门控 r2>0。"""
    P('')
    P('=== [T] 0 < r 且 r*r 下溢为 0 的用例：真 kernel vs golden')
    for kname in ('v262-q2rep', 'v247-onecore'):
        exe, h = build(KERNELS[kname], kname)
        if exe is None:
            continue
        P('  -- %s' % kname)
        for corp in ('old519', 'pairwise178', 'full1800'):
            tot = diff = slots = elems = 0
            for fn in CL.list_cases(CORPORA[corp]):
                path = os.path.join(CORPORA[corp], fn)
                case, meta = CL.load(path)
                if meta['degenerate']:
                    continue
                r = float(case.r)
                with np.errstate(over='ignore', invalid='ignore'):
                    r2_ = np.float32(np.float32(r) * np.float32(r))
                if not (r > 0.0) or float(r2_) != 0.0:
                    continue
                tot += 1
                want = R.golden(case, 'closed-attr-global-scan')
                got, p = run_kernel(exe, path, meta['m'], meta['k'], bn=1)
                if got is None:
                    continue
                ns, ne = cmp_to_golden(got, want)
                if ns or ne:
                    diff += 1
                    slots += ns
                    elems += ne
            P('     %-12s 0<r 且 r2==0 的用例 %4d 条 : 与 golden 不一致 %d 条（槽 %d / 元素 %d）'
              % (corp, tot, diff, slots, elems))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--validate', action='store_true')
    ap.add_argument('--rzero', action='store_true')
    ap.add_argument('--probes', action='store_true')
    ap.add_argument('--band', action='store_true')
    ap.add_argument('--tiny', action='store_true')
    ap.add_argument('--all', action='store_true')
    a = ap.parse_args()
    os.makedirs(WORK, exist_ok=True)
    P('源 md5: radius_ref.py=%s  radius_hostsim.py=%s'
      % (hashlib.md5(open(REF, 'rb').read()).hexdigest(),
         hashlib.md5(open(HOSTSIM, 'rb').read()).hexdigest()))
    for k, v in KERNELS.items():
        P('  kernel %-14s md5=%s' % (k, hashlib.md5(open(v, 'rb').read()).hexdigest()))
    if a.validate or a.all:
        validate()
    if a.band:
        band()
    if a.tiny:
        tiny()
    if a.rzero or a.all:
        rzero()
    if a.probes or a.all:
        probes()
    with io.open(OUTF, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(lines) + '\n')
    print('\n-> %s' % OUTF)
    return 0


if __name__ == '__main__':
    sys.exit(main())
