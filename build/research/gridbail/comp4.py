# -*- coding: utf-8 -*-
"""v339 两道门的 **组合编译证据**：把 core 段的两个宏切成 4 种组合，各自真编译一次。

目的：证明"下一发只改一道门"在编译层面成立 ——
`GRID_GATE_AMORT` / `GRID_GATE_PRUNE` 任一被置 0 时，被关掉那一段（含 `(void)cand;` 兜底）
都能独立编过，不产生未用变量 / 悬空引用。

注：编译与 TU 生成复用 `build/research/gridtile/ab.py::compose()`（它会在网格目录里
写 `_tu_comp4_<tag>.cpp` 并编译；失败时抛 SystemExit，这里捕获后记为一条失败行）。

输出 build/research/gridbail/COMPILE4.txt（UTF-8 + LF），最后一行 RESULT: PASS/FAIL。
"""
import io
import os
import subprocess
import sys
import importlib.util

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
GXX = r'C:\mingw64\bin\g++.exe'
KERNEL = os.path.join(ROOT, 'ops', 'radius', 'v339-gridbail', 'op_kernel', 'radius.cpp')


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


AB = _load(os.path.join(ROOT, 'build', 'research', 'gridtile', 'ab.py'), 'ab_gridtile')
SIM = AB.SIM

VARIANTS = [
    ('11', 1, 1, '本包原样：两道门都开'),
    ('01', 0, 1, '只关摊薄门（保留剪枝自检）'),
    ('10', 1, 0, '只关剪枝自检门（保留摊薄门）'),
    ('00', 0, 0, '两道门都关 ⇒ 退化成"无门网格"（编译层面对照）'),
]


def main():
    ver = subprocess.run([GXX, '--version'], capture_output=True, text=True,
                         encoding='utf-8', errors='replace')
    base_core = SIM.extract_core(KERNEL)
    lines = ['=' * 92,
             '[gridbail] v339 两道门的组合编译证据（4 种宏组合 × 整份 core 段拼 TU）',
             '=' * 92,
             '编译器: ' + (ver.stdout or '').strip().split('\n')[0],
             '源: %s（%d B）' % (os.path.relpath(KERNEL, ROOT).replace('\\', '/'),
                                os.path.getsize(KERNEL)),
             'core 段: %d 行 / %d B' % (len(base_core.split('\n')), len(base_core.encode('utf-8'))),
             '']
    ok = True
    for tag, am, pr, note in VARIANTS:
        core = base_core
        broken = False
        for name, val in (('GRID_GATE_AMORT', am), ('GRID_GATE_PRUNE', pr)):
            old = '#define %s 1' % name
            if old not in core:
                lines.append('!! core 段里找不到 "%s"' % old)
                ok = broken = True
                continue
            core = core.replace(old, '#define %s %d' % (name, val))
        if broken:
            continue
        lines.append('--- AMORT=%d PRUNE=%d（%s）---' % (am, pr, note))
        try:
            exe = AB.compose(core, True, 'comp4_' + tag)
            rc, exe_sz = 0, os.path.getsize(exe)
        except SystemExit:
            rc, exe_sz = 1, -1
        tu = os.path.join(AB.HERE, '_tu_comp4_%s.cpp' % tag)
        lines.append('  TU: %s   exe: %s'
                     % (('%d B' % os.path.getsize(tu)) if os.path.exists(tu) else '-',
                        ('%d B' % exe_sz) if rc == 0 else '-'))
        lines.append('  exit=%d' % rc)
        if rc != 0:
            ok = False
        lines.append('')
    txt = '\n'.join(lines)
    print(txt)
    with io.open(os.path.join(HERE, 'COMPILE4.txt'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(txt + '\n')
    print('RESULT: %s' % ('PASS' if ok else 'FAIL'))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
