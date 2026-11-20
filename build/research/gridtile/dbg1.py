# -*- coding: utf-8 -*-
# [gridtile] 单例调试：跑指定用例的 base/v327/v332 三列，打印 stderr 与前若干处差异上下文
import io
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ab  # noqa: E402

name = sys.argv[1] if len(sys.argv) > 1 else 'd2-n2048-k4'
bn = int(sys.argv[2]) if len(sys.argv) > 2 else 1
qblk = int(sys.argv[3]) if len(sys.argv) > 3 else 0
NCTX = int(sys.argv[4]) if len(sys.argv) > 4 else 8

cases = dict(ab.case_list())
case = cases[name]
casepath = os.path.join(HERE, '_dbg_case.txt')
ab.REF.dump_case(case, casepath)
E = case.y.shape[0] * case.k
print('name=%s n=%d m=%d d=%d k=%d r=%r ign=%r E=%d bn=%d qblk=%d'
      % (name, case.x.shape[0], case.y.shape[0], case.x.shape[1], case.k, case.r,
         getattr(case, 'ignore_same', None), E, bn, qblk))
order = ['base', 'v327', 'v332']
outs = {}
for tag in order:
    path, dv = ab.PKGS[tag]
    exe = ab.compose(ab.SIM.extract_core(path), dv, 'dbg_' + tag)
    o = os.path.join(HERE, '_dbg_%s.txt' % tag)
    p = subprocess.run([exe, casepath, o, '0', str(bn), str(qblk), '0', '0'],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    print('--- %s rc=%d stderr=%s' % (tag, p.returncode, (p.stderr or '').strip()[:200]))
    if p.returncode == 0:
        with io.open(o, 'rb') as f:
            outs[tag] = f.read().split()
tb = outs.get('base')
if tb is None:
    raise SystemExit('base 失败')
for tag in ('v327', 'v332'):
    tt = outs.get(tag)
    if tt is None:
        continue
    if len(tt) != len(tb):
        print('%s LEN %d vs %d' % (tag, len(tt), len(tb)))
        continue
    diffs = [i for i, (a, b) in enumerate(zip(tb, tt)) if a != b]
    print('%s: %d diff of %d tokens' % (tag, len(diffs), len(tb)))
    for i in diffs[:NCTX]:
        print('   tok %d (row%s slot%s): base=%s %s=%s' % (
            i, '0' if i - 1 < E else '1', ((i - 1) % E) if i > 0 else -1,
            tb[i].decode(), tag, tt[i].decode()))
