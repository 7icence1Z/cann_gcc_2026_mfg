# -*- coding: utf-8 -*-
"""build/copack/probe_run.py —— 用 real_shape_bn40 的夹具编一次、跑一个形状、把 PM 计数打出来。"""
import importlib.util
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, ROOT)


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def main():
    pkg = sys.argv[1] if len(sys.argv) > 1 else 'v2587-copack'
    which = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    rs = load('real_shape_bn40', os.path.join(ROOT, 'build', 'real_shape_bn40.py'))
    rs.PKG = pkg
    exe, cdt, nq = rs.build_exe(pkg)
    name, n, m, d, k, r, dt, ign, same = rs.CASES[which]
    c = rs.ab.case_of(name, n, m, d, k, r, ign=bool(ign), dtype=dt,
                      seed=(rs.zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                      same=same, bx=1, by=1, half=400)[1]
    od = os.path.join(ROOT, 'build', 'copack', '_out')
    os.makedirs(od, exist_ok=True)
    out = os.path.join(od, 'probe_%s_%d.txt' % (name, os.getpid()))
    raw, err = rs.ab.run(exe, c, out, rs.BN)
    print('case=%s compile=%.1fs raw=%s' % (name, cdt, 'OK' if raw is not None else 'CRASH'))
    for ln in (err or '').split('\n'):
        if ln.startswith('PM ') or ln.startswith('CP ') or ln.startswith('QB ') \
                or ln.startswith('DB ') or ln.startswith('DBAL'):
            print(ln)
    if raw is not None:
        ok, msg, det = rs.RS.cmp_gold(raw, c)
        print('golden:', ok, msg)


if __name__ == '__main__':
    main()
