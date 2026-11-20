# -*- coding: utf-8 -*-
"""v40：把 PROBE.md 的声明并进 NOTES.md（pack_gate 只白名单 NOTES.md，多出的 PROBE.md 会让 S1 失败）。"""
from pathlib import Path

d = Path(r'ops\radius\v40-probe-meta')
note = d / 'NOTES.md'
probe = d / 'PROBE.md'
body = probe.read_text(encoding='utf-8') if probe.exists() else ''
head = note.read_text(encoding='utf-8') if note.exists() else '# v40-probe-meta\n'
note.write_text(head.rstrip() + '\n\n' + body.strip() + '\n', encoding='utf-8', newline='\n')
if probe.exists():
    probe.unlink()
print('NOTES.md =', note.stat().st_size, 'B; PROBE.md exists =', probe.exists())
