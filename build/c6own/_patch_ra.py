# -*- coding: utf-8 -*-
import io
p = r'build\c6own\t4_get_census.py'
t = io.open(p, encoding='utf-8').read()
subs = [
    ("def build_exe(pkg):", "def build_exe(pkg, ra=False):"),
    ("""    shim = RS.SHIMBASE
    for old, new in ((SHIM_GET_OLD, SHIM_GET_NEW), (SHIM_SET_OLD, SHIM_SET_NEW)):""",
     """    shim = RS.SHIMBASE
    reps = ((SHIM_GET_OLD, SHIM_GET_RA), (SHIM_SET_OLD, SHIM_SET_RA)) if ra else \\
           ((SHIM_GET_OLD, SHIM_GET_NEW), (SHIM_SET_OLD, SHIM_SET_NEW))
    for old, new in reps:"""),
    ("        DECL2, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,",
     "        DECL2 + (RA_DECL if ra else ''), ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,"),
    ("""        core, RS.RUNTIME, drv + DUMP3,
    ]
    tag = '_cen_' + pkg""",
     """        core, RS.RUNTIME, drv + DUMP3 + (RA_DUMP if ra else ''),
    ]
    tag = ('_ra_' if ra else '_cen_') + pkg"""),
    ("    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],",
     "    flags = ['-O1', '-g', '-fno-inline', '-no-pie'] if ra else ['-O2']\n"
     "    p = subprocess.run([ab.GXX] + flags + ['-std=c++17', '-w', '-pthread', '-o', exe, tu],"),
]
for old, new in subs:
    assert t.count(old) == 1, old[:50]
    t = t.replace(old, new)
io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
print('patched ok')
