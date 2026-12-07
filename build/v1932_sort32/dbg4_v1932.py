# -*- coding: utf-8 -*-
"""v1932 几何/回退探针运行器：按**用例名**跑，先把该用例 dump 成 _case.txt 再执行。

为什么单独一个脚本：dbg3_v1932.py 只编译探针 TU，用例文件要调用方自己放好
（踩过：残留的 _case.txt 是别的用例，读出来的 GEOM 全是上一次的形状）。

用法： python -X utf8 -B build/v1932_sort32/dbg4_v1932.py <用例名> [bn] [开关...]
      开关原样透传给驱动的 argv[4:]，例如 `0` / `1`（col）、`40`（bn）。
"""
import io
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_v1932_sort32 as T          # noqa: E402

EXTRA_PATHS = ('ops/radius/v1923-dma-tiling/op_kernel/radius.cpp',)


def find_case(name):
    for c in T.matrix() + T.frozen():
        if c['name'] == name:
            return c['case']
    raise SystemExit('没有这个用例: %s' % name)


def main():
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    name = sys.argv[1]
    tail = sys.argv[2:] or ['1']
    case = find_case(name)
    probe = os.path.join(HERE, 'dbg3_v1932.py')
    # 复用 dbg3 的注入逻辑：先让它把 TU 编出来（它会用当前 _case.txt 跑一次，无所谓）
    subprocess.run([sys.executable, '-X', 'utf8', '-B', probe, '1', '1'],
                   capture_output=True, text=True, encoding='utf-8', errors='replace')
    cf = os.path.join(T.RUN, '_case.txt')
    T.REF.dump_case(case, cf)
    exe = os.path.join(T.RUN, '_on_geom.exe')
    of = os.path.join(T.RUN, '_o_geom.txt')
    p = subprocess.run([exe, cf, of, '1'] + tail, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    print('=== %s  argv=%r' % (name, tail))
    seen = set()
    for ln in (p.stderr or '').split('\n'):
        if ln.startswith(('GEOM', 'BAIL', 'BLK', 'ST', 'CANARY', 'VIOL')):
            key = ln.split(' ')[0]
            if key in ('GEOM', 'GEOM2') and ln in seen:
                continue
            seen.add(ln)
            print('  ' + ln)


if __name__ == '__main__':
    main()
