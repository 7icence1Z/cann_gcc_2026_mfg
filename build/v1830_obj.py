# -*- coding: utf-8 -*-
"""体积税探针：同一个 stub TU 骨架下，各包编出来的 .o 有多大。

为什么用它：体积税按**目标码**计，不按注释/源字节计。`-DV1830_BIN_OFF=1` 把新臂
变成 `if constexpr (1) { return false; }` ⇒ 编译器把整段体删掉 ⇒
`size(on) − size(BIN_OFF)` 就是**新臂真正的目标码增量**，与别的包比更干净。

用法：python -B build\\v1830_obj.py
"""
import importlib.util
import io
import os
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('ab2dt', os.path.join(HERE, 'research', '2dtile', 'ab2dt.py'))
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, 'research', '2dtile', '_obj')
os.makedirs(OUTD, exist_ok=True)
ROOT = os.path.dirname(HERE)


def sec_sizes(obj):
    """尽量报 .text / .rodata 大小（没有 objdump 就返回 None）。"""
    try:
        p = subprocess.run(['objdump', '-h', obj], capture_output=True, text=True)
        if p.returncode != 0:
            return None
        d = {}
        for ln in p.stdout.split('\n'):
            f = ln.split()
            if len(f) >= 3 and f[1].startswith('.'):
                try:
                    d[f[1]] = int(f[2], 16)
                except ValueError:
                    pass
        return d
    except Exception:
        return None


def build(pkg, tag, extra=()):
    kernel = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    shim = io.open(ab.SHIM, encoding='utf-8').read()
    drv = io.open(ab.DRV, encoding='utf-8').read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(kernel)
    parts = ['// obj probe %s %s' % (pkg, tag), ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
             shim, 'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1', core, drv]
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (pkg, tag))
    io.open(tu, 'w', encoding='utf-8', newline='\n').write('\n'.join(parts))
    obj = os.path.join(OUTD, '_%s_%s.o' % (pkg, tag))
    cmd = [ab.GXX, '-O2', '-std=c++17', '-w'] + list(extra) + ['-c', '-o', obj, tu]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        print((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s %s' % (pkg, tag))
    return os.path.getsize(obj), os.path.getsize(tu), sec_sizes(obj)


def main():
    rows = []
    for pkg, tag, extra in [
        ('v1801-c6lean',           'base', ()),
        ('v1791-small-direct-gm',  's1791', ()),
        ('v1820-c6bin',            'p1820', ()),
        ('v1830-c6bin2',           'on', ()),
        ('v1830-c6bin2',           'off', ('-DV1830_BIN_OFF=1',)),
    ]:
        sz, tusz, sec = build(pkg, tag, extra)
        rows.append((pkg, tag, sz, tusz, sec))
    print('%-24s %-6s %10s %10s %10s' % ('包', 'tag', 'TU 源字节', '.o 字节', '.text 字节'))
    for pkg, tag, sz, tusz, sec in rows:
        tx = sec.get('.text') if sec else None
        print('%-24s %-6s %10d %10d %10s' % (pkg, tag, tusz, sz, tx if tx is not None else '-'))
    d = dict(((p, t), s) for p, t, s, _, _ in rows)
    print()
    print('新臂真正目标码增量  = %d B' % (d[('v1830-c6bin2', 'on')] - d[('v1830-c6bin2', 'off')]))
    print('相对血统包 v1801    = %d B' % (d[('v1830-c6bin2', 'on')] - d[('v1801-c6lean', 'base')]))
    print('相对 v1791         = %d B' % (d[('v1830-c6bin2', 'on')] - d[('v1791-small-direct-gm', 's1791')]))
    print('相对前作 v1820      = %d B' % (d[('v1830-c6bin2', 'on')] - d[('v1820-c6bin', 'p1820')]))


if __name__ == '__main__':
    main()
