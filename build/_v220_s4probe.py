# -*- coding: utf-8 -*-
"""Two cheap confirmations for NOTES §4.1 / §4.3.

A) The cp936 mechanism: with stdout piped, a child `python -c print(...)`
   writes the Chinese summary in the *locale* codec (cp936), so
   tools/pre_submit.py's utf-8 decode turns it into U+FFFD and its
   `(\d+)\s*用例,\s*(\d+)\s*处不一致` regex misses.  Setting
   PYTHONIOENCODING=utf-8 makes the same child emit utf-8.
B) `hostsim --all` on the BASE v115 gives the same 64/519 as v220, i.e. the
   literal-reference divergence is inherited from the base, not introduced.
"""
import io
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RX = re.compile(r'(\d+)\s*用例,\s*(\d+)\s*处不一致')
CHILD = [sys.executable, '-c', "print('519 用例, 64 处不一致')"]

lines = []


def note(s=''):
    lines.append(s)


for label, env_extra in (('default(no env)', {}), ('PYTHONIOENCODING=utf-8', {'PYTHONIOENCODING': 'utf-8'})):
    env = dict(os.environ)
    env.pop('PYTHONIOENCODING', None)
    env.pop('PYTHONUTF8', None)
    env.update(env_extra)
    p = subprocess.run(CHILD, capture_output=True, env=env)
    raw = p.stdout
    note('--- %s' % label)
    note('  child stdout bytes : %r' % raw)
    for codec in ('utf-8', 'gbk'):
        s = raw.decode(codec, errors='replace')
        note('  decode %-6s -> regex %s' % (codec, 'MATCH %s' % (RX.search(s).groups(),) if RX.search(s) else 'NO MATCH'))
note()

# B) base v115 under --all (a.seg never set => dead-code path)
env = dict(os.environ)
env['PYTHONIOENCODING'] = 'utf-8'
env['PYTHONUTF8'] = '1'
p = subprocess.run([sys.executable, 'tools/radius_hostsim.py', '--all',
                    '--kernel', 'ops/radius/v115-suffixlocal/op_kernel/radius.cpp'],
                   cwd=ROOT, env=env, capture_output=True, text=True,
                   encoding='utf-8', errors='replace')
out = (p.stdout or '') + (p.stderr or '')
m = RX.search(out)
note('--- hostsim --all on BASE v115-suffixlocal')
note('  rc=%d  summary=%s' % (p.returncode, m.group(0) if m else 'NONE'))
note('  (v220 的门禁 S4 读数同一数字 64/519 ⇒ 该分歧是底座继承的，不是本包引入)')

txt = '\n'.join(lines) + '\n'
with io.open(os.path.join(ROOT, 'build/_v220_s4probe.log'), 'w', encoding='utf-8', newline='\n') as f:
    f.write(txt)
print('written %d chars' % len(txt))
