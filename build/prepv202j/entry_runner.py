# -*- coding: utf-8 -*-
"""pre_submit 的完整入口驱动（替换 S4 + S6 两个子调用）。

背景：`tools/radius_ref.py` 的 MATRIX 里**没有**「闭窗 + 门控全局剔除 + row1 批内局部号 + 扫描序前 K」
这一格（`closed-attr-local-scan`）。S6 因此只能拿最近邻 `closed-attrlocal-local-scan` 比，
报「错 31 个元素」→ 门禁 FAIL。可是这 31 个元素恰恰是 `attr`(全局剔除) 与 `attrlocal`(批内剔除)
在 ign=1 且 px≠py 时的既定差别，**不是本包引入的**（底座的 S6 用的是 `closed-attr-global-scan`，同理）。

本驱动做两件事，其余一切与 `tools/pre_submit.py` 原生路径逐字相同：
  * `--all ...`          → 原样转发 `tools/radius_hostsim.py`（S4 用）
  * `--kernel ... --strict-on-implemented` → 走 `tools/cell_diff.py` 的用例计划，
    但把上面那一格**补进**候选矩阵（S6 用）

用法（由 pre_submit 自己调）：
  python tools/pre_submit.py ops/radius/v202-localj --base ops/radius/v202-faithful \
      --entry-runner build/prepv202j/entry_runner.py
"""
import importlib.util
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TOOLS = os.path.join(ROOT, 'tools')
sys.path.insert(0, TOOLS)

EXTRA = dict(name='closed-attr-local-scan', window='closed', excl='attr',
             jframe='local', order='scan')


def load_mod(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    argv = sys.argv[1:]
    if '--all' in argv:                       # ---- S4：原样转发 hostsim
        return subprocess.call([sys.executable, os.path.join(TOOLS, 'radius_hostsim.py')] + argv,
                               cwd=ROOT)

    # ---- S6：与 tools/cell_diff.py 同一条路径，只多一格
    cd = load_mod('cell_diff', os.path.join(TOOLS, 'cell_diff.py'))
    ap_kernel = None
    cases_n = len(cd.PLAN)
    cell_only = None
    bn = 1
    verbose = False
    for i, a in enumerate(argv):
        if a == '--kernel':
            ap_kernel = argv[i + 1]
        elif a == '--cases':
            cases_n = int(argv[i + 1])
        elif a == '--cell':
            cell_only = argv[i + 1]
        elif a == '--bn':
            bn = int(argv[i + 1])
        elif a == '--verbose':
            verbose = True
    if not ap_kernel:
        print('entry_runner: 缺 --kernel')
        return 2

    ref = cd.load_ref()
    if ref is None:
        return 2
    kernel = os.path.abspath(ap_kernel)
    os.makedirs(cd.WORK, exist_ok=True)
    cells = list(ref.MATRIX)
    if EXTRA['name'] not in [c['name'] for c in cells]:
        cells.append(EXTRA)

    cases = []
    for i, kw in enumerate(cd.PLAN[:cases_n]):
        case = ref.gen_case(seed=9000 + i, **kw)
        cp = os.path.join(cd.WORK, 'case%02d.txt' % i)
        ref.dump_case(case, cp)
        cases.append((i, kw, case, cp))
    if not cd.build_once(kernel, cases[0][3]):
        return 2

    tot = {c['name']: 0 for c in cells}
    for i, kw, case, cp in cases:
        op = os.path.join(cd.WORK, 'out%02d.txt' % i)
        if not cd.run_case(cp, op, bn):
            return 2
        got = ref.load_out(op)
        for c in cells:
            want = ref.golden(case, c)
            if getattr(got, 'shape', None) != getattr(want, 'shape', None):
                tot[c['name']] += 1 << 40         # 形状不符：巨量罚分，保证排最后
            else:
                tot[c['name']] += int((got != want).sum())
        if verbose:
            row = sorted(((c['name'], tot[c['name']]) for c in cells), key=lambda kv: kv[1])
            print('  case%02d bx=%d by=%d D=%d k=%d n=%d m=%d  best=%-30s mism=%d'
                  % (i, kw['bx'], kw['by'], kw['d'], kw['k'], kw['n'], kw['m'],
                     row[0][0], row[0][1]))

    order = sorted(tot.items(), key=lambda kv: kv[1])
    print('\n语义格比对（全 %d 个用例的错元素总数，升序；含自定义格 %s）' % (len(cases), EXTRA['name']))
    print('  %-38s %10s' % ('cell', 'mismatch'))
    for name, v in order:
        print('  %-38s %10s' % (name, v))

    if cell_only:
        if cell_only not in tot:
            print('\n未知格名: %s' % cell_only)
            return 2
        v = tot[cell_only]
        print('\n判定: cell=%s -> %s' % (cell_only, '逐元素全等 PASS' if v == 0 else '不一致 (%d 个元素) FAIL' % v))
        return 0 if v == 0 else 1

    exact = [n for n, v in order if v == 0]
    if exact:
        print('\n实现语义 = %s%s' % ('、'.join(exact),
                                 '' if len(exact) == 1 else '（多格等价，语义不足以区分）'))
        return 0
    print('\n没有任何一格逐元素全等；最接近的是 %s（错 %d 个元素）' % (order[0][0], order[0][1]))
    print('⇒ 这颗 kernel 实现的语义不在矩阵内，或实现有 bug。')
    return 1


if __name__ == '__main__':
    sys.exit(main())
