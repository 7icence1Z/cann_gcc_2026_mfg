# -*- coding: utf-8 -*-
"""Run build/v2202_suite/run_suite.py against a package staged OUTSIDE ops/radius.

ops/radius is write-protected for this session, so we repoint the suite's ROOT at a
throw-away tree that only contains <root>/ops/radius/<name> (copied from the staged dir).
Everything else (shim, cases, golden, OUTD) stays on the real build/ paths.

Usage:
  python -X utf8 -B devlab_tmp/v2640/runsuite.py <src_dir> <pkg_name> [--keep]
"""
import importlib.util
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SUITE = os.path.join(ROOT, 'build', 'v2202_suite', 'run_suite.py')


def main(argv):
    src, name = argv[0], argv[1]
    rest = argv[2:]
    if not os.path.isdir(src):
        raise SystemExit('src not found: %s' % src)

    spec = importlib.util.spec_from_file_location('rs2202', SUITE)
    rs = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rs)

    tmp = os.path.join(HERE, '_simroot')
    dst = os.path.join(tmp, 'ops', 'radius', name)
    if os.path.isdir(tmp):
        shutil.rmtree(tmp)
    shutil.copytree(src, dst)
    outd = os.path.join(tmp, '_out')
    os.makedirs(outd, exist_ok=True)
    rs.ROOT = tmp
    rs.OUTD = outd
    rs.ab.OUTD = outd
    rs.ab.CASE = os.path.join(outd, '_case_%d.txt' % os.getpid())
    print('[runsuite] staged %s -> %s  out=%s' % (src, dst, outd))
    return rs.main(['run_suite.py', name] + rest)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(main(sys.argv[1:]) or 0)
