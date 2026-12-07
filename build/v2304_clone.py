# -*- coding: utf-8 -*-
"""克隆 v2303_qn / v2295_probe 为 v2304 专用版（只换包名、输出目录、PACKS 标签）。

冻结区规矩：`build/v2303_qn.py` 与 `build/v2295_probe.py` 一个字都不改，本脚本只读取它们。
用法：python -B build\v2304_clone.py
"""
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def rw(name_in, name_out, subs):
    p = os.path.join(ROOT, 'build', name_in)
    s = io.open(p, encoding='utf-8').read()
    for a, b in subs:
        n = s.count(a)
        if n < 1:
            print('FATAL %s: 找不到 %r' % (name_in, a))
            return False
        s = s.replace(a, b)
    out = os.path.join(ROOT, 'build', name_out)
    io.open(out, 'w', encoding='utf-8', newline='\n').write(s)
    print('%-18s -> %-18s %7d B' % (name_in, name_out, len(s.encode('utf-8'))))
    return True


def main():
    ok = rw('v2303_qn.py', 'v2304_qn.py', [
        ("('3', 'v2303-c6-sp512-qs')", "('4', 'v2304-c6-batchcast')"),
        ('v2303_out', 'v2304_out'),
        ('v2303_qn', 'v2304_qn'),
    ])
    ok = rw('v2295_probe.py', 'v2304_probe.py', [
        ("CHILD = 'v2303-c6-sp512-qs'", "CHILD = 'v2304-c6-batchcast'"),
        ('v2295_out', 'v2304_probe_out'),
        ('v2295_probe', 'v2304_probe'),
    ]) and ok
    # 校验
    q = io.open(os.path.join(ROOT, 'build', 'v2304_qn.py'), encoding='utf-8').read()
    p = io.open(os.path.join(ROOT, 'build', 'v2304_probe.py'), encoding='utf-8').read()
    for tag, cond in [
        ('qn  PACKS 含 v2304', "('4', 'v2304-c6-batchcast')" in q),
        ('qn  无 v2303 残留', 'v2303-c6-sp512-qs' not in q),
        ('probe CHILD=v2304', "CHILD = 'v2304-c6-batchcast'" in p),
        ('probe 无 v2303 残留', 'v2303-c6-sp512-qs' not in p),
    ]:
        print('%-20s %s' % (tag, 'OK' if cond else 'FAIL'))
        ok = ok and cond
    print('RESULT: ' + ('OK' if ok else 'FAIL'))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
