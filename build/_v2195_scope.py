# -*- coding: utf-8 -*-
import io
import subprocess
import sys

p = subprocess.run([sys.executable, '-B', 'handoff/gpt/tools/check_scope.py', '--check'],
                   capture_output=True, cwd='.')
for enc in ('utf-8', 'gbk', 'utf-16'):
    try:
        out = (p.stdout + p.stderr).decode(enc)
        break
    except Exception:
        out = None
if out is None:
    out = (p.stdout + p.stderr).decode('utf-8', 'replace')
io.open('build/_scope2.out', 'w', encoding='utf-8', newline='\n').write(out)
print('rc', p.returncode, 'len', len(out))
for ln in out.split('\n'):
    if ('ERROR' in ln) or ('RESULT' in ln) or ('v2195' in ln) or ('FAIL' in ln):
        print(ln)
