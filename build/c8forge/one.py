"""build/c8forge/one.py —— c8 真形状夹具（**主口径**）：每个 (用例, bn) 单元都按
「base / new / 三个变异体」五路跑一次，同一进程、同一用例文件、同一 bn。

为什么要和 mk.py 并存：mk.py 的两个 exe **都先编、再批量跑**；在这个模式下我观测到
变异体列会给出 `batch=0`（落到厚路径）这种**自相矛盾**的读数（变异体只改了
`CompareScalar` 的掩码基址，结构上不可能改变入口闸门）。而本脚本「编一次 → 逐单元跑」
给出的是自洽读数，所以**本文档所有引用的夹具读数都取自本脚本**（口径记在 NOTES）。

  python -X utf8 -B build/c8forge/one.py            # 全部用例
  python -X utf8 -B build/c8forge/one.py --only=c8-n1770-k16-by4
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), 'build', 'research', '2dtile'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), 'build', 'v2202_suite'))

import mk                                              # noqa: E402

JOBS = [(mk.BASE, 'base', None), (mk.NEW, 'new', None),
        (mk.NEW, 'new_mut_mk8off', 'mk8off'),
        (mk.NEW, 'new_mut_dupzero', 'dupzero'),
        (mk.NEW, 'new_mut_nomerge', 'nomerge')]


def main(argv):
    only = None
    for a in argv[1:]:
        if a.startswith('--only='):
            only = a.split('=', 1)[1]
    exes = []
    for pkg, tag, mut in JOBS:
        exes.append((tag, mk.build_exe(pkg, tag, mut)))
    print('编译 OK: %d 个 exe' % len(exes))
    rows = []
    for spec in mk.CASES:
        name, n, m, d, k, r, dt, ign, bx, by, bns = spec
        if only and only not in name:
            continue
        case = mk.ab.case_of(name, n, m, d, k, r, ign=bool(ign), dtype=dt,
                             seed=(mk.zlib_crc(name) & 0xFFFF) + 7, bx=bx, by=by)
        g = mk.gold(case)
        for bn in bns:
            res = {}
            for tag, exe in exes:
                out = os.path.join(mk.OUTD, '_o_%s_b%d_%s.txt' % (name, bn, tag))
                raw, err = mk.run(exe, case, out, bn)
                res[tag] = (raw, mk.stat(err))
                if os.environ.get('C8V'):
                    sys.stderr.write('[C8V] %s b%d %s exe=%s\n%s\n'
                                     % (name, bn, tag, os.path.basename(exe), err))
            rb = res['base'][0]
            line = {}
            line['case'] = name
            line['bn'] = bn
            line['base'] = mk.cmp_g(rb, g) if rb is not None else 'CRASH'
            line['new'] = mk.cmp_g(res['new'][0], g) if res['new'][0] is not None else 'CRASH'
            line['same'] = ('OK' if (rb is not None and res['new'][0] is not None
                                     and rb == res['new'][0]) else 'DIFF')
            line['same_nm'] = ('OK' if (rb is not None and res['new_mut_nomerge'][0] is not None
                                        and rb == res['new_mut_nomerge'][0]) else 'DIFF')
            TAG3 = {'base': 'bas', 'new': 'new', 'new_mut_nomerge': 'nme'}
            for t in ('base', 'new', 'new_mut_nomerge'):
                for key in ('batch', 'query', 'vec', 'bar'):
                    line['%s.%s' % (TAG3[t], key)] = res[t][1].get(key, -1)
            rows.append(line)
            print('%-20s b%-2d gold=%-4s new=%-4s base==new %-4s base==nomerge %-4s'
                  '  batch %3d->%-3d(nm %-3d)  q %3d->%-3d  vec %4d->%-4d(%+d)  bar %4d->%-4d(%+d)'
                  '  mut: mk8off=%-9s dupzero=%s'
                  % (name, bn, line['base'], line['new'], line['same'], line['same_nm'],
                     line['bas.batch'], line['new.batch'], line['nme.batch'],
                     line['bas.query'], line['new.query'],
                     line['bas.vec'], line['new.vec'], line['new.vec'] - line['bas.vec'],
                     line['bas.bar'], line['new.bar'], line['new.bar'] - line['bas.bar'],
                     mk.cmp_g(res['new_mut_mk8off'][0], g) if res['new_mut_mk8off'][0] is not None else 'CRASH',
                     mk.cmp_g(res['new_mut_dupzero'][0], g) if res['new_mut_dupzero'][0] is not None else 'CRASH'))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
