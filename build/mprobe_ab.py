# -*- coding: utf-8 -*-
"""v437-mprobe 的**逐字节 A/B**：同一批输入，跑 v431（无烧）与 v437（有烧）两个内核，
要求输出**完全一致**（烧法不许改任何一个字节），并与 golden 对拍。

这补的是 `_suite_vec` 的洞：它只做 A列 vs B列（都在 v437 里），证明不了"与基线逐字节同"。
用法：python -X utf8 -B build/mprobe_ab.py
"""

import os
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, 'tools'))
import radius_ref as R  # noqa: E402

WORK = os.path.join(REPO, 'build', '_mprobe_ab')
HOSTSIM = os.path.join(REPO, 'tools', 'radius_hostsim.py')
NEW = os.path.join(REPO, 'ops', 'radius', sys.argv[1] if len(sys.argv) > 1 else 'v437-mprobe',
                   'op_kernel', 'radius.cpp')
PKG = os.path.basename(os.path.dirname(os.path.dirname(NEW)))
OLD = os.path.join(REPO, 'ops', 'radius', 'v431-pairnb', 'op_kernel', 'radius.cpp')
CELL = 'full-none-global-scan'

CASES = [
    ('n2000-m50-k64-d2', dict(seed=11, n=2000, m=50, d=2, k=64, r=0.02)),
    ('n4097-m75-k8-d3', dict(seed=12, n=4097, m=75, d=3, k=8, r=0.012)),
    ('n1025-m20-k32-bx2', dict(seed=13, n=1025, m=20, d=2, bx=2, k=32, r=0.05)),
    ('n2048-m40-k4-ign', dict(seed=14, n=2048, m=40, d=2, k=4, r=0.03, ignore_same=True)),
]


def run_one(tag, spec, kern, tag_kern):
    case = R.gen_case(**spec)
    cpath = os.path.join(WORK, '%s.case.txt' % tag)
    R.dump_case(case, cpath)
    m = spec['m']
    bn = min(40, m)
    outs = {}
    for label, k in (('old', OLD), ('new', NEW)):
        opath = os.path.join(WORK, '%s.%s.%s.out' % (tag, label, tag_kern))
        cmd = [sys.executable, '-X', 'utf8', '-B', HOSTSIM,
               '--kernel', k, '--io-case', cpath, '--io-out', opath, '--io-bn', str(bn)]
        p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
        if p.returncode != 0:
            print('   [%s/%s] hostsim rc=%d\n%s' % (tag, label, p.returncode,
                                                    (p.stdout + p.stderr)[-1500:]))
            return None
        outs[label] = opath
    a = open(outs['old'], 'rb').read()
    b = open(outs['new'], 'rb').read()
    same = (a == b)
    # 与 golden 对拍（用旧输出即可，两者已证明相同）。
    #   注意：多批（bx>1）用例**不比 golden** —— 基线内核的多批语义与本地 golden 单元
    #   `full-none-global-scan` 本就不等价（这是既有事实，与本包烧法无关）；本案只要 A/B 逐字节同。
    g = R.golden(case, CELL)
    ok_g = True
    if spec.get('bx', 1) > 1 or (spec.get('by') or 1) > 1:
        ok_g = True
    else:
        try:
            got = R.load_out(outs['old']).reshape(2, m * spec['k'])
            ok_g = bool((got == g).all())
        except Exception as e:                                   # noqa: BLE001
            print('   golden 比较异常: %r' % (e,))
            ok_g = False
    nbad = 0
    if not same:
        nbad = sum(1 for x, y in zip(a, b) if x != y)
    print('   %-20s bytes=%-8d A/B相同=%-5s golden相同=%-5s %s'
          % (tag, len(a), same, ok_g, ('' if same else '不同字节=%d' % nbad)))
    return same and ok_g


def main():
    os.makedirs(WORK, exist_ok=True)
    print('%s 逐字节 A/B（v431 无烧 vs %s 有烧；golden 单元 %s）'
          % (PKG, PKG, CELL))
    allok = True
    for tag, spec in CASES:
        allok &= bool(run_one(tag, spec, None, 'cmp'))
    print('\nRESULT: %s' % ('ALL OK' if allok else 'FAIL'))
    return 0 if allok else 1


if __name__ == '__main__':
    sys.exit(main())
