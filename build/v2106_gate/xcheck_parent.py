# -*- coding: utf-8 -*-
""" [v2106] 交叉核对：把同一份 67 例驱动指向**父包 v2104**，只跑 3 例，
    证明 c3-r1deg / c3-r2deg / c6-k15-r200 的 coverage-audit FAIL 是**父包就有的夹具标签问题**，
    与 v2106 的改动无关（探针 14/15 在 RadiusGlobalCSR 入口门控里，v2106 的差分从 L4241 起）。"""
import io, os, sys, subprocess
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'build', 'v2106_gate', '_run_v2106_child.py')
OUTD = os.path.join(ROOT, 'build', 'v2106_gate', '_xcheck')
os.makedirs(OUTD, exist_ok=True)
GEN = os.path.join(ROOT, 'build', 'v2106_gate', '_xcheck_v2104.py')
with io.open(SRC, encoding='utf-8', newline='') as f:
    src = f.read()
for old, new in (("PKG = 'v2106-csr-runmerge-firstk'", "PKG = 'v2104-combo-c3c6-csr'"),
                 ("OUTD = r'%s'" % os.path.join(ROOT, 'build', 'v2106_gate', '_out'),
                  "OUTD = r'%s'" % OUTD),
                 ("v2106_child.json", "xcheck_v2104.json")):
    if src.count(old) != 1:
        raise SystemExit('anchor %r x%d' % (old[:40], src.count(old)))
    src = src.replace(old, new)
with io.open(GEN, 'w', encoding='utf-8', newline='\n') as f:
    f.write(src)
print('generated', GEN)
sys.exit(subprocess.call([sys.executable, '-X', 'utf8', '-B', GEN] + sys.argv[1:]))
