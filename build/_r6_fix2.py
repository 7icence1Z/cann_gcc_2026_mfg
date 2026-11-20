import pathlib
p = pathlib.Path(r"D:\cann_gcc_2026_mfg\build\devlab\research\c6\r6_gen13.py")
s = p.read_text(encoding="utf-8")
s = s.replace('    $H/driver ${1:-20} ${2:-32} ${3:-3}', '    $H/driver %s')
s = s.replace('tmpl = """#!/bin/bash', 'import os\nARGS = os.environ.get("R6_ARGS", "10 32 2048 20000 3")\ntmpl = """#!/bin/bash')
s = s.replace('""" % drv', '""" % (drv, ARGS)')
p.write_text(s, encoding="utf-8", newline="\n")
print("patched")
