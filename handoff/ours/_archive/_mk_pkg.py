# -*- coding: utf-8 -*-
"""Build the GPT hand-off package tree (code + sandbox). Docs are written separately."""
import io
import os
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # repo root
PKG = os.path.join(ROOT, 'handoff', 'gpt-radius-research-20261120', 'package')
BASE = os.path.join(ROOT, 'ops', 'radius', 'v373-ntab')

def ensure(p):
    os.makedirs(p, exist_ok=True)

def cp(src, dst):
    ensure(os.path.dirname(dst))
    shutil.copyfile(src, dst)
    return os.path.getsize(dst)

# ---------- kernel / host sources ----------
n = 0
n += cp(os.path.join(BASE, 'op_kernel', 'radius.cpp'), os.path.join(PKG, '03_code', 'kernel', 'radius.cpp'))
n += cp(os.path.join(BASE, 'op_kernel', 'radius_tiling.h'), os.path.join(PKG, '03_code', 'kernel', 'radius_tiling.h'))
n += cp(os.path.join(BASE, 'op_kernel', 'tiling_key_radius.h'), os.path.join(PKG, '03_code', 'kernel', 'tiling_key_radius.h'))
n += cp(os.path.join(BASE, 'op_host', 'radius.cpp'), os.path.join(PKG, '03_code', 'kernel', 'op_host_radius.cpp'))
n += cp(os.path.join(BASE, 'op_host', 'CMakeLists.txt'), os.path.join(PKG, '03_code', 'kernel', 'op_host_CMakeLists.txt'))
n += cp(os.path.join(BASE, 'op_kernel', 'CMakeLists.txt'), os.path.join(PKG, '03_code', 'kernel', 'op_kernel_CMakeLists.txt'))
n += cp(os.path.join(BASE, 'CMakeLists.txt'), os.path.join(PKG, '03_code', 'kernel', 'CMakeLists.txt'))

# ---------- sandbox harness ----------
H = os.path.join(PKG, '04_sandbox', 'harness')
ensure(H)
for f in ('shim2dt.h', 'drv.cpp'):
    n += cp(os.path.join(ROOT, 'build', 'research', '2dtile', f), os.path.join(H, f))
n += cp(os.path.join(ROOT, 'tools', 'radius_hostsim.py'), os.path.join(H, 'radius_hostsim.py'))
n += cp(os.path.join(ROOT, 'tools', 'radius_ref.py'), os.path.join(H, 'radius_ref.py'))
n += cp(os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py'), os.path.join(H, 'ab2dt.py'))

# patch ab2dt.py: make paths relative to the sandbox, compiler from env, empty PKG
p = os.path.join(H, 'ab2dt.py')
s = io.open(p, encoding='utf-8', newline='').read()
pairs = [
    ("ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))",
     "ROOT = os.path.dirname(HERE)          # [handoff] sandbox root = package/04_sandbox"),
    ("sys.path.insert(0, os.path.join(ROOT, 'tools'))",
     "sys.path.insert(0, HERE)"),
    ("REF = _load(os.path.join(ROOT, 'tools', 'radius_ref.py'), 'radius_ref')",
     "REF = _load(os.path.join(HERE, 'radius_ref.py'), 'radius_ref')"),
    ("SIM = _load(os.path.join(ROOT, 'tools', 'radius_hostsim.py'), 'radius_hostsim')",
     "SIM = _load(os.path.join(HERE, 'radius_hostsim.py'), 'radius_hostsim')"),
    ("GXX = r'C:\\mingw64\\bin\\g++.exe'",
     "GXX = os.environ.get('GXX') or shutil.which('g++') or 'g++'"),
    ("OUTD = os.path.join(HERE, '_out')",
     "OUTD = os.path.join(ROOT, 'work', '_out')"),
    ("CASE = os.path.join(HERE, '_case.txt')",
     "CASE = os.path.join(OUTD, '_case.txt')"),
]
for a, b in pairs:
    assert s.count(a) == 1, ('missing/dup', a)
    s = s.replace(a, b)
# PKG: compose() is not used by suite.py; keep the dict empty so a wrong call fails loudly
s = s.replace("import hashlib", "import hashlib\nimport shutil", 1)
start = s.index("PKG = {")
end = s.index("VECCOL", start)
s = s[:start] + "PKG = {}          # [handoff] suite.py 自己注入；compose() 不在这里用\n" + s[end:]
io.open(p, 'w', encoding='utf-8', newline='\n').write(s)

# ---------- editable kernel copy ----------
n += cp(os.path.join(BASE, 'op_kernel', 'radius.cpp'), os.path.join(PKG, '04_sandbox', 'work', 'radius.cpp'))
print('copied bytes:', n)
print('pkg tree at:', PKG)
