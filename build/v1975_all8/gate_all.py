# -*- coding: utf-8 -*-
"""并发跑全套门禁（**墙钟 < 30 s** 的目标靠并发达成，不是靠减用例）。

六个子进程同时起：五道常设门 + 本包新建的 test_v1975.py。各脚本的输出目录互不相同
（`_suite` / `_suite_cells` / `_suite_seg` / `_suite_pc` / 本包的 `_out`）⇒ 无共享临时文件。
`solo=True` 时退化成串行，用于报告"串行合计 43 s / 并发 ~13 s"两个口径。

用法: python -X utf8 -B build/v1975_all8/gate_all.py [包名] [--solo]
"""
import concurrent.futures as cf
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
PY = sys.executable
argv = [a for a in sys.argv[1:] if not a.startswith('-')]
PKG = argv[0] if argv else 'v1975-all8-breakthrough'
SOLO = '--solo' in sys.argv
PARENT = 'ops/radius/v1942-cells-novs'

GATES = [
    ('_suite_vec',   ['build/_suite_vec.py', PKG],                        'PASS'),
    ('_suite_cells', ['build/_suite_cells.py', PKG],                      'PASS'),
    ('_suite_seg',   ['build/_suite_seg.py', PKG],                        'PASS'),
    ('v1032_pc bn40', ['build/v1032_pc.py', PKG, '40'],                   'PASS'),
    ('_prefire',     ['build/_prefire_check.py', 'ops/radius/' + PKG,
                      '--parent', PARENT],                                'PASS'),
    ('test_v1975',   [os.path.join('build', 'v1975_all8', 'test_v1975.py'), PKG], 'PASS'),
]


def run(one):
    name, args, want = one
    t0 = time.time()
    cmd = [PY, '-X', 'utf8', '-B'] + args
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True)
    out = (p.stdout or b'').decode('utf-8', 'replace')
    err = (p.stderr or b'').decode('utf-8', 'replace')
    tail = [l for l in out.split('\n') if l.strip()][-1:] or ['']
    ok = (p.returncode == 0) and (want in out)
    return dict(name=name, ok=ok, sec=time.time() - t0, last=tail[0], out=out, err=err)


def main():
    t0 = time.time()
    if SOLO:
        res = [run(g) for g in GATES]
    else:
        with cf.ThreadPoolExecutor(max_workers=len(GATES)) as ex:
            res = list(ex.map(run, GATES))
    for r in res:
        print('%-14s %-6s %6.1fs   %s' % (r['name'], 'OK' if r['ok'] else 'FAIL',
                                         r['sec'], r['last'][:110]))
        if not r['ok']:
            for l in (r['out'] + r['err']).split('\n'):
                if ('FAIL' in l) or ('RESULT' in l) or ('error' in l) or ('Error' in l):
                    print('      | ' + l[:150])
    tot = time.time() - t0
    print('')
    print('serial sum = %.1fs   wall = %.1fs   (%s)'
          % (sum(r['sec'] for r in res), tot, 'solo' if SOLO else 'concurrent'))
    bad = [r['name'] for r in res if not r['ok']]
    print('RESULT: %s%s' % ('ALL PASS' if not bad else 'FAIL: ' + ','.join(bad),
                            '' if not bad else ''))
    return 0 if not bad else 1


sys.exit(main())
