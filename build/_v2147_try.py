# -*- coding: utf-8 -*-
"""v2147 功能冒烟：A(标量链) vs B(本包) 在一个 c6 用例上 bn=40 对拍 + 打印每核插桩。"""
import io
import os
import sys

import _v2147_cc as cc

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
ab = cc.ab
v36 = cc.v36


def build(kernel_path, vec, stat=None):
    if stat is None:
        stat = vec
    tu = cc.build_tu(kernel_path, stat=stat)
    if not vec:
        # A 列：不给 `RADIUS_HAVE_VEC`（`_v2147_cc.build_tu` 里写死了 1）
        tu = tu.replace('\n#define RADIUS_HAVE_VEC 1\n', '\n// A 列：标量链\n')
    return tu


def main():
    kb = os.path.join(ROOT, 'ops/radius/v2147-c6-ub2d/op_kernel/radius.cpp')
    kp = os.path.join(ROOT, 'ops/radius/v2136-c2-thin-unlock/op_kernel/radius.cpp')
    exB = cc.compile_tu(build(kb, True), 'B')
    exA = cc.compile_tu(build(kb, False), 'A')
    exP = cc.compile_tu(build(kp, True, stat=False), 'P')
    if exB is None or exA is None or exP is None:
        print('COMPILE FAIL', exA, exB, exP)
        return 1
    print('编译 OK: A=%s B=%s P=%s' % (os.path.basename(exA), os.path.basename(exB), os.path.basename(exP)))
    bad = 0
    for (name, n, m, k, r, half) in (('c6-n4096-m1024-k3-r0.1', 4096, 1024, 3, 0.1, 400),
                                     ('c6-n8192-m1024-k3-r0.1', 8192, 1024, 3, 0.1, 400),
                                     ('c6-n8192-m1024-k3-r2.0', 8192, 1024, 3, 2.0, 400),
                                     ('c6-n8192-m21846-k3-r0.1', 8192, 21846, 3, 0.1, 400)):
        c = v36.mk_case(name, n, m, 2, k, r, 0, 0, half, [0, n], [0, m])
        outs = {}
        for tag, exe in (('A', exA), ('B', exB), ('P', exP)):
            o = os.path.join(cc.OUTD, 'try_%s.txt' % tag)
            outs[tag] = ab.run(exe, c, o, 40, 0, 1, 0)
        ra, ea = outs['A']
        rb, eb = outs['B']
        rp, ep = outs['P']
        cores = v36.cores_of(eb)
        arm = sum(x['arm'] for x in cores)
        sc = sum(x['sc'] for x in cores)
        hit = sum(1 for x in cores if x['arm'] > 0)
        gy = max([x['gy'] for x in cores] or [0])
        br = min([x['br'] for x in cores if x['br'] > 0] or [0])
        ab_ok = (ra == rb)
        ap_ok = (ra == rp)
        print('  %-26s A==B:%-5s A==P:%-5s cores=%-3d arm=%-6d hit=%-3d sc=%-8d '
              'gy=%-3d st=%-3s minB/r=%.3f  avgScan/q=%.1f  n/scan=%.2fx'
              % (name, ab_ok, ap_ok, len(cores), arm, hit, sc, gy,
                 sorted(set(x['st'] for x in cores)),
                 br / 1000.0, (sc / arm if arm else 0.0), (n * arm / sc if sc else 0.0)))
        if not ab_ok:
            bad += 1
            print('     !!! A!=B @%d' % v36.first_diff(ra, rb))
        if not ap_ok:
            print('     (父包 A!=P @%d)' % v36.first_diff(ra, rp))
    print('RESULT:', 'PASS' if bad == 0 else 'FAIL %d' % bad)
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
