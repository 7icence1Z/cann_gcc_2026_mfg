# -*- coding: utf-8 -*-
"""逐函数机器码普查（可靠版）：`-ffunction-sections` + `size -A` 的**段大小**。

为什么不用 `nm --print-size`：MinGW COFF 目标的 size 字段在整文件 TU 上会给出
  明显不可能的值（单函数报 32768 B 而全 `.text` 才 34624 B）⇒ 逐符号字节**不可信**。
  而 `-ffunction-sections` 让每个函数独占一个 `.text$_Z...` 段，段长就是机器码长度 ⇒ 精确。

输出：段长降序 + 按 `RadiusRunRange<DD,FP16>` 四实例归类 + 总计。
用法： python -B build/devlab/slim/sec_census.py [--core|--full] <pkg> ...
"""
import io
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import census as C        # noqa: E402
import full_census as F   # noqa: E402

SIZE = C.SIZE


def sections(obj):
    p = subprocess.run([SIZE, '-A', obj], capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    rows = []
    for line in p.stdout.split('\n'):
        t = line.split()
        if len(t) >= 2 and t[0].startswith('.text'):
            try:
                rows.append((int(t[1]), t[0]))
            except ValueError:
                pass
    rows.sort(reverse=True)
    return rows


def compile_fs(tu, name):
    obj = os.path.join(C.OUT, name + '.o')
    p = subprocess.run([C.GXX, '-O2', '-c', '-std=c++17', '-w', '-ffp-contract=off',
                        '-ffunction-sections', '-fno-asynchronous-unwind-tables',
                        '-o', obj, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    return obj, p


def demangle(names):
    if not names:
        return {}
    p = subprocess.run([r'C:\mingw64\bin\c++filt.exe'] + names,
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    out = (p.stdout or '').split('\n')
    return {n: (out[i] if i < len(out) else n) for i, n in enumerate(names)}


def pretty(sec, dm):
    # .text$_ZN12_GLOBAL__N_113RadiusRunRangeILi3ELb0EEEv...  ⇒ 用 c++filt 还原
    m = sec
    if m.startswith('.text$'):
        m = m[len('.text$'):]
    return dm.get(m, m)


def run(pkg, mode):
    tag = ('f_' if mode == 'full' else 'sf_') + pkg.replace('-', '_')
    if mode == 'full':
        tu, cl = F.build(pkg, tag)
    else:
        tu, cl = C.build_tu(pkg, tag)
    obj, p = compile_fs(tu, tag)
    if p.returncode != 0:
        print('!! %s compile fail\n%s' % (pkg, (p.stderr or '')[:900]))
        return None
    rows = sections(obj)
    tot = sum(s for s, n in rows)
    names = [pretty(n, {}) for s, n in rows]
    dm = demangle(names)
    print('=== %-12s [%s]  src=%6d  段数=%3d  .text 合计=%6d B'
          % (pkg, mode, cl, len(rows), tot))
    print('    %8s  %s' % ('bytes', 'section / function'))
    for s, n in rows[:16]:
        print('    %8d  %s' % (s, C.short(demangle([pretty(n, {})]).get(pretty(n, {}), n))))
    return tot


if __name__ == '__main__':
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    mode = 'full' if '--full' in sys.argv else 'core'
    for a in (args or ['v373-ntab', 'v379-slim']):
        run(a, mode)
