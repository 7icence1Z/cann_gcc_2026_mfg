# -*- coding: utf-8 -*-
"""临时诊断：按 hostsim 的方式编译 DRIVER 并直接跑，看 exe 的完整 tail（不截断）。"""
import importlib.util
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
HOSTSIM = os.path.join(ROOT, 'tools', 'radius_hostsim.py')
KERNEL = os.path.join(ROOT, 'ops', 'radius', 'v325-multiplex', 'op_kernel', 'radius.cpp')


def load_sim():
    spec = importlib.util.spec_from_file_location('radius_hostsim', HOSTSIM)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


m = load_sim()
core = m.extract_core(KERNEL)
DRIVER = (m.DRIVER.replace('__G_SEG__', '0').replace('__G_POLICY__', '0')
          .replace('__G_CAPR__', '456').replace('__SEG_ASSIGN__', ';')
          .replace('__QBLK_ASSIGN__', ''))
src = m.PRELUDE + m.HELPER + m.HALF_REF + core + DRIVER
outd = os.path.join(ROOT, 'build', 'research', 'halfdecode', 'diag')
os.makedirs(outd, exist_ok=True)
sp = os.path.join(outd, 'sim.cpp')
exe = os.path.join(outd, 'sim.exe')
with open(sp, 'w', encoding='utf-8', newline='\n') as f:
    f.write(src)
p = subprocess.run(['g++', '-O1', '-std=c++17', '-w', '-o', exe, sp], capture_output=True, text=True,
                   encoding='utf-8', errors='replace')
print('compile rc', p.returncode)
if p.returncode:
    print(p.stderr[:4000])
    sys.exit(2)
r = subprocess.run([exe], capture_output=True)
print('run rc', r.returncode, 'out', len(r.stdout), 'err', len(r.stderr))
t = r.stdout.decode('utf-8', 'replace')
open(os.path.join(outd, 'sim_stdout.txt'), 'wb').write(r.stdout)
print('--- tail 12 lines (ascii-escaped) ---')
for ln in t.splitlines()[-12:]:
    print(ln.encode('ascii', 'backslashreplace').decode())
