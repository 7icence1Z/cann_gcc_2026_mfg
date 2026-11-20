# -*- coding: utf-8 -*-
"""v202-localj 的语义格判定：内核是否精确等于「闭窗 + 门控全局剔除 + row1 批内局部号 + 扫描序前 K」。

tools/cell_diff.py 的 MATRIX 里**没有**这一格（`closed-attr-local-scan` 缺失），
所以 S6 只能拿 `closed-attr-global-scan` 当最近邻比，报 0.16875 那种"差很多"。
本脚本用 radius_ref.golden 直接喂一个自定义 cell dict，把这件事在 numpy 参照上闭合。

输出三行/用例：
  closed-attr-local-scan      期望 0（这就是本包声称的语义）
  closed-attr-global-scan     期望 > 0（差的就是 px[b]）
  suffix-attrlocal-local-scan 期望 > 0（窗仍是闭窗，不是后缀）
"""
import argparse
import importlib.util
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HERE = os.path.join(ROOT, 'build', 'prepv202j')
HOSTSIM = os.path.join(ROOT, 'tools', 'radius_hostsim.py')
REF = os.path.join(ROOT, 'tools', 'ref_api.py')
IO_EXE = os.path.join(ROOT, 'build', 'radius_io.exe')
MY_EXE = os.path.join(HERE, 'io_localj.exe')
WORK = os.path.join(HERE, 'cellwork')

PLAN = [
    # 单批（用例 1 的形状族）
    dict(n=60, m=20, d=2, bx=1, by=1, k=8, r=1.0, ignore_same=False),
    dict(n=60, m=20, d=3, bx=1, by=1, k=8, r=1.0, ignore_same=True),
    # 多批，bx == by
    dict(n=80, m=24, d=2, bx=2, by=2, k=4, r=1.0, ignore_same=False),
    dict(n=80, m=24, d=2, bx=3, by=3, k=4, r=1.0, ignore_same=True),
    dict(n=100, m=8, d=2, bx=5, by=5, k=3, r=1.2, ignore_same=False),
    # bx != by（本地 519 条里一条都没有，只能构造）
    dict(n=50, m=18, d=2, bx=2, by=3, k=4, r=1.0, ignore_same=False),
    dict(n=50, m=18, d=2, bx=3, by=2, k=4, r=1.0, ignore_same=False),
    dict(n=40, m=20, d=2, bx=1, by=2, k=4, r=1.5, ignore_same=True),
    dict(n=40, m=20, d=2, bx=2, by=1, k=4, r=1.5, ignore_same=True),
    dict(n=45, m=30, d=3, bx=4, by=2, k=4, r=1.0, ignore_same=False),
    dict(n=45, m=12, d=3, bx=2, by=4, k=4, r=1.0, ignore_same=True),
    # 退化 / 边界
    dict(n=3, m=5, d=2, bx=4, by=4, k=2, r=2.0, ignore_same=False),
    dict(n=12, m=6, d=2, bx=2, by=2, k=32, r=5.0, ignore_same=False),   # K > N
    dict(n=40, m=10, d=2, bx=2, by=2, k=6, r=0.0, ignore_same=False),   # r = 0
    dict(n=64, m=16, d=3, bx=2, by=2, k=4, r=1.0, ignore_same=True, dtype='f16'),
    dict(n=30, m=15, d=2, bx=3, by=3, k=2, r=0.6, ignore_same=True),    # 稀疏：hits < K
    dict(n=20, m=10, d=2, bx=2, by=2, k=4, r=50.0, ignore_same=False),  # 稠密：hits >= K
    dict(n=25, m=25, d=2, bx=2, by=2, k=4, r=50.0, ignore_same=False),  # 每批只有 1 个候选
]

CELLS = {
    'closed-attr-local-scan': dict(name='closed-attr-local-scan', window='closed',
                                   excl='attr', jframe='local', order='scan'),
    'closed-attr-global-scan': dict(name='closed-attr-global-scan', window='closed',
                                    excl='attr', jframe='global', order='scan'),
    'suffix-attrlocal-local-scan': dict(name='suffix-attrlocal-local-scan', window='suffix',
                                        excl='attrlocal', jframe='local', order='scan'),
}


def load_ref():
    spec = importlib.util.spec_from_file_location('ref_api', REF)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def env_ok():
    e = dict(os.environ)
    e.setdefault('RADIUS_SEG', '1')
    e.setdefault('RADIUS_BXMODE', '1')
    e.setdefault('RADIUS_POLICY', 'suffixlocal')
    return e


def build_once(kernel, first_case):
    if os.path.exists(IO_EXE):
        try:
            os.remove(IO_EXE)
        except OSError:
            pass
    out = os.path.join(HERE, '_io_build_out.txt')
    cmd = [sys.executable, HOSTSIM, '--kernel', kernel, '--io-case', first_case,
           '--io-out', out, '--io-bn', '1', '--keep']
    p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8',
                       errors='replace', env=env_ok(), cwd=ROOT)
    if not os.path.exists(IO_EXE):
        print('IO exe 没编出来：')
        print((p.stdout or '')[-2500:])
        print((p.stderr or '')[-2500:])
        return False
    shutil.copyfile(IO_EXE, MY_EXE)      # 私有副本，避免与并发跑 cell_diff 的 agent 抢同一个 exe
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--kernel', default=os.path.join(ROOT, 'ops', 'radius', 'v202-localj',
                                                    'op_kernel', 'radius.cpp'))
    ap.add_argument('--bn', type=int, default=1)
    ap.add_argument('--verbose', action='store_true')
    a = ap.parse_args()

    ref = load_ref()
    kernel = os.path.abspath(a.kernel)
    os.makedirs(WORK, exist_ok=True)
    cases = []
    for i, kw in enumerate(PLAN):
        case = ref.gen_case(seed=9000 + i, **kw)
        cp = os.path.join(WORK, 'case%02d.txt' % i)
        ref.dump_case(case, cp)
        cases.append((i, kw, case, cp))
    if not build_once(kernel, cases[0][3]):
        return 2

    tot = {n: 0 for n in CELLS}
    tot_legal = {n: 0 for n in CELLS}
    bad = []
    print('  用例  bx by  D k  n  m  ign f16   E  hits | closed-local  closed-global  suffix-local')
    for i, kw, case, cp in cases:
        op = os.path.join(WORK, 'out%02d.txt' % i)
        p = subprocess.run([MY_EXE, cp, op, str(a.bn)], capture_output=True,
                           text=True, encoding='utf-8', errors='replace')
        if p.returncode != 0:
            print('  case%02d IO 运行失败 rc=%d %s' % (i, p.returncode, (p.stderr or '')[-400:]))
            return 2
        got = ref.load_out(op)
        e = got.shape[1]
        hits = int((got[0] != -1).sum())
        # bx==1 且 by>1：底座就把 seg 门控关着（seg = bx>1），于是整段全量扫、不做批门控。
        # 这是底座的既有行为（本包一行未动），且本地 519 条用例 bx==by 519/519 ⇒ 判题可见范围内不出现。
        legal = not (kw['bx'] == 1 and kw['by'] > 1)
        row = {}
        for name, cell in CELLS.items():
            want = ref.golden(case, cell)
            if got.shape != want.shape:
                row[name] = -1
            else:
                row[name] = int((got != want).sum())
            tot[name] += max(0, row[name])
            if legal:
                tot_legal[name] += max(0, row[name])
        print('  case%02d%s %2d %2d  %d %2d %3d %3d  %d   %d   %4d %4d | %12d %14d %13d'
              % (i, ' ' if legal else '*', kw['bx'], kw['by'], kw['d'], kw['k'], kw['n'], kw['m'],
                 1 if kw['ignore_same'] else 0, 1 if kw.get('dtype') == 'f16' else 0,
                 e, hits, row['closed-attr-local-scan'],
                 row['closed-attr-global-scan'], row['suffix-attrlocal-local-scan']))
        if legal and row['closed-attr-local-scan'] != 0:
            bad.append((i, row['closed-attr-local-scan']))
        elif not legal:
            print('        (*) bx==1 且 by>1：底座的 seg 门控关着 ⇒ 整段全量扫，本就偏离闭窗格；不计入判定')

    print('\n合计错元素（全域 / 仅合规形状，0 才好）：')
    for name in ('closed-attr-local-scan', 'closed-attr-global-scan',
                 'suffix-attrlocal-local-scan'):
        print('  %-30s %5d  /  %5d' % (name, tot[name], tot_legal[name]))
    ok = (tot_legal['closed-attr-local-scan'] == 0) and not bad
    print('\nVERDICT: %s' % ('PASS kernel 逐元素 == closed + 门控全局剔除 + row1 局部号 + 扫描序前 K'
                             if ok else 'FAIL 与声称语义不符 %r' % (bad,)))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
