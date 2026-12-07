import sys, importlib.util

spec = importlib.util.spec_from_file_location('ub', r'build/_v549ab/ub.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

cmd = sys.argv[1]
out = m.sh(cmd, 120)
print(out if isinstance(out, str) else out)
