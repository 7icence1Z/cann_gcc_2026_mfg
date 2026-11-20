# -*- coding: utf-8 -*-
"""v343-tinypro 交付前自检：编码 / 行尾 / 控制字符 / 疑似 sid（会被 shots.py 误收）"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
NOTES = ROOT / 'ops/radius/v343-tinypro/NOTES.md'
SID = re.compile(r'\b[0-9a-f]{24}\b')

raw = NOTES.read_bytes()
txt = raw.decode('utf-8')            # 解不开就直接抛：证明是合法 UTF-8
print('bytes      =', len(raw))
print('CRLF       =', raw.count(b'\r\n'))
print('lone CR    =', raw.count(b'\r') - raw.count(b'\r\n'))
ctrl = sorted({c for c in txt if ord(c) < 0x20 and c not in '\n\t'})
print('ctrl chars =', [hex(ord(c)) for c in ctrl] or 'none')
print('sid-like   =', SID.findall(txt) or 'none')
print('必需逐字句 =', '若 c3–c6 中出现任何一格变慢超过 10%，说明我动了共享路径、立刻回退' in txt)
for sec in ('## §1', '## §2', '## §3', '## §4', '## §5', '## §6'):
    print('  %-8s %s' % (sec, 'OK' if sec in txt else 'MISSING'))
