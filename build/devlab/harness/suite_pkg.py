"""Run build/_suite_vec.py against a package that lives OUTSIDE ops/ (e.g. build/devlab/pkg/*).

The shared gate hardcodes ops/radius/<PKG>/op_kernel/radius.cpp, and PKG is also used in the
TU/exe filenames (so a path cannot be smuggled through it). This driver re-executes the very
same gate source with only that one line swapped to read $SUITE_KERNEL, and PKG set to a slug.
Nothing under build/_suite_vec.py is modified.

Usage: python -B build\\devlab\\harness\\suite_pkg.py build/devlab/pkg/v378-s2ub [-v]
"""
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
GATE = os.path.join(ROOT, 'build', '_suite_vec.py')

pkg_dir = os.path.abspath(sys.argv[1])
kernel = os.path.join(pkg_dir, 'op_kernel', 'radius.cpp')
assert os.path.isfile(kernel), kernel

src = io.open(GATE, encoding='utf-8').read()
old = "KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')"
assert src.count(old) == 1, 'gate source changed; re-check the anchor'
src = src.replace(old, "KERNEL = os.environ['SUITE_KERNEL']")
os.environ['SUITE_KERNEL'] = kernel

slug = os.path.basename(pkg_dir)
sys.argv = ['_suite_vec.py', slug] + [a for a in sys.argv[2:]]
g = {'__name__': '__main__', '__file__': GATE}
exec(compile(src, GATE, 'exec'), g)
