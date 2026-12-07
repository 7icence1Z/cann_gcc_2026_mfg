# -*- coding: utf-8 -*-
"""Verify .secret/agent_boot.txt: decode the embedded base64+gzip payload and sanity-check the agent."""
import base64
import gzip
import io
import json
import re
import pathlib

ROOT = pathlib.Path(r'D:\cann_gcc_2026_mfg')
boot = (ROOT / '.secret' / 'agent_boot.txt').read_text(encoding='utf-8', errors='replace')
m = re.search(r"echo '([A-Za-z0-9+/=]+)'", boot)
print('bootstrap line length :', len(boot.strip()))
print('payload b64 length    :', len(m.group(1)) if m else 'NOT FOUND')
if m:
    raw = gzip.decompress(base64.b64decode(m.group(1)))
    src = raw.decode('utf-8', errors='replace')
    print('decoded agent.py      : %d B, %d lines' % (len(raw), src.count('\n')))
    for pat in ('9502', '/ping', '/run', 'X-Tok', 'PORT'):
        print('  contains %-8s : %s' % (pat, pat in src))
    (ROOT / 'build' / '_agent_decoded.py').write_text(src, encoding='utf-8')
    print('wrote build/_agent_decoded.py for inspection')
info = json.loads((ROOT / '.secret' / 'agent_info.json').read_text(encoding='utf-8'))
print('token in bootstrap    :', info['token'] in boot)
print('port in bootstrap     :', str(info['port']) in boot)
