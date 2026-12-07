# -*- coding: utf-8 -*-
"""v1840-c6bin3 目标码体积探针（复用 build/v1830_obj.py 的 build()，只换包清单）。

用途（AGENTS §5 第 5 条 / §0.1「体积税」）：新臂的 `.text` 增量决定给没碰的格子加多少税。
  · 新臂真正目标码增量 = on − off（off = `-DV1830_BIN_OFF=1`，同一份源码编成恒 false）
"""
import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))

try:
    sys.stdout.reconfigure(errors='replace')
except Exception:
    pass


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


O = _load(os.path.join(HERE, 'v1830_obj.py'), 'obj30')

PKGS = [
    ('v1801-c6lean',    'base',   ()),
    ('v1820-c6bin',     'p1820',  ()),
    ('v1830-c6bin2',    'b1830',  ()),
    ('v1840-c6bin3',    'on',     ()),
    ('v1840-c6bin3',    'off',    ('-DV1830_BIN_OFF=1',)),
    ('v1840-c6bin3',    'nb24',   ('-DV1830_NB1=24',)),
    ('v1840-c6bin3',    'nb32',   ('-DV1830_NB1=32',)),
]


def main():
    rows = []
    for pkg, tag, extra in PKGS:
        sz, tusz, sec = O.build(pkg, tag, extra)
        rows.append((pkg, tag, sz, tusz, sec))
    print('%-24s %-6s %10s %10s %10s' % ('包', 'tag', 'TU 源字节', '.o 字节', '.text 字节'))
    for pkg, tag, sz, tusz, sec in rows:
        tx = sec.get('.text') if sec else None
        print('%-24s %-6s %10d %10d %10s' % (pkg, tag, tusz, sz, tx if tx is not None else '-'))
    d = dict(((p, t), s) for p, t, s, _, _ in rows)
    print()
    print('新臂真正目标码增量  = %d B' % (d[('v1840-c6bin3', 'on')] - d[('v1840-c6bin3', 'off')]))
    print('相对血统包 v1801    = %d B' % (d[('v1840-c6bin3', 'on')] - d[('v1801-c6lean', 'base')]))
    print('相对前作 v1820      = %d B' % (d[('v1840-c6bin3', 'on')] - d[('v1820-c6bin', 'p1820')]))
    print('相对被判负 v1830    = %d B' % (d[('v1840-c6bin3', 'on')] - d[('v1830-c6bin2', 'b1830')]))
    return 0


if __name__ == '__main__':
    sys.exit(main())
