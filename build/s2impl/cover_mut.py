# -*- coding: utf-8 -*-
"""覆盖证据：变异测试（mutation test）—— 证明 cells 的 8 个用例**真的执行**了 S2 的新分支。

做法：不碰交付包，把 v1013 的内核复制到 build/s2impl/mut/，注入**一行**语义破坏，
再用同一套 `_suite_cells.py` 逻辑跑 8 个用例：
  · 若新分支被真跑 ⇒ 结果必须 **FAIL**（而且能指出首个差异）
  · 若新分支是死码 ⇒ 结果仍然 PASS（那就是"空覆盖"）
"""
import io, os, subprocess, sys

sys.stdout.reconfigure(encoding='utf-8') if hasattr(sys.stdout, 'reconfigure') else None
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
SUITE = os.path.join(ROOT, 'build', '_suite_cells.py')
SRC = os.path.join(ROOT, 'ops', 'radius', 'v1013-cellcmpt3', 'op_kernel', 'radius.cpp')
MUT = os.path.join(HERE, 'mut')

MUTANTS = [
    ('M1 rows 指向同一个点（RadiusCellScan 内一行）',
     'rowsC.SetValue((uint32_t)(found+j), st + u.hits.GetValue(j)/(4*DD));',
     'rowsC.SetValue((uint32_t)(found+j), st);'),
    ('M2 批步长 4→8（RadiusQueryCells 的分批循环）',
     'for (int base=cellLo; cellLo>=0 && base<cellHi; base+=u.nc) {',
     'for (int base=cellLo; cellLo>=0 && base<cellHi; base+=2*u.nc) {'),
    ('M3 进臂即崩（探针：本用例到底有没有进 cells 臂）',
     '    RadiusCellUB u;\n    LocalTensor<int64_t> stridePairs(TPosition::VECCALC,0,u.xslab/2);',
     '    __builtin_trap();\n'
     '    RadiusCellUB u;\n    LocalTensor<int64_t> stridePairs(TPosition::VECCALC,0,u.xslab/2);'),
    ('M4 进函数即崩（探针：入口闸内/外）',
     '    const int64_t slots=a.m*a.k;',
     '    __builtin_trap();\n    const int64_t slots=a.m*a.k;'),
]


def patched_suite():
    with io.open(SUITE, encoding='utf-8', newline='') as f:
        txt = f.read()
    subs = [
        ("KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')",
         "KERNEL = os.path.join(os.environ['MUTROOT'], 'op_kernel', 'radius.cpp')"),
        ("HERE = os.path.dirname(os.path.abspath(__file__))",
         "HERE = r'%s'" % os.path.join(ROOT, 'build')),
    ]
    for old, new in subs:
        assert txt.count(old) == 1, 'suite source drift: %s' % old[:40]
        txt = txt.replace(old, new)
    p = os.path.join(HERE, '_suite_cells_mut.py')
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(txt)
    return p


def run(name, needle, repl):
    with io.open(SRC, encoding='utf-8', newline='') as f:
        src = f.read()
    n = src.count(needle)
    if n != 1:
        print('!! %s: 命中 %d 次，变异无法唯一注入' % (name, n))
        return None
    out = src.replace(needle, repl)
    d = os.path.join(MUT, 'op_kernel')
    os.makedirs(d, exist_ok=True)
    with io.open(os.path.join(d, 'radius.cpp'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(out)
    env = dict(os.environ)
    env['MUTROOT'] = MUT
    env['PYTHONIOENCODING'] = 'utf-8'
    p = subprocess.run([sys.executable, '-B', patched_suite(), 'v1013mut'],
                       capture_output=True, text=True, encoding='utf-8', errors='replace', env=env)
    tail = [l for l in (p.stdout or '').split('\n') if 'A==B' in l or 'RESULT' in l or '失败' in l]
    print('== %s' % name)
    for l in tail:
        print(l)
    if 'RESULT' not in (p.stdout or ''):
        print('!! 套件没跑完（不是"捕获到变异"）：rc=%d' % p.returncode)
        print((p.stdout or '')[-800:] + (p.stderr or '')[-800:])
        return 'BROKEN'
    print('')
    return p.returncode


if __name__ == '__main__':
    muts = MUTANTS
    if len(sys.argv) > 1:
        muts = [m for m in MUTANTS if m[0].split()[0] == sys.argv[1]]
    rc = []
    for m in muts:
        rc.append(run(*m))
    nfail = sum(1 for r in rc if r == 1)
    print('MUTANTS DETECTED: %d / %d   (返回码 1 = 套件报 FAIL = 变异被捕获 = 新分支确实执行)'
          % (nfail, len(rc)))