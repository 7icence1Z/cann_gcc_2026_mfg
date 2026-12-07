import importlib.util, sys, io, os, subprocess
sys.stdout.reconfigure(encoding="utf-8")
spec = importlib.util.spec_from_file_location("cg", r"build/cb01/c6gate/cov.py")
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
s = m.SHAPES['c6-10400']
gx, gy = m.uniform(s['n'], s['m'], s['d'], seed=11, half=s['half'], grid=s['grid'])
c = m.mkcase(gx, gy, 0.0, s['k'])
exe = m.compose('par')
out = os.path.join(m.OUTD, 'dbg.txt')
raw, err = m.ab.run(exe, c, out, 40)
print("raw tokens", len(raw.split()) if raw else None)
print("stderr lines:", len((err or '').split('\n')))
print('\n'.join((err or '').split('\n')[:20]))
