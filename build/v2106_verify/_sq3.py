# -*- coding: utf-8 -*-
import io
t = io.open('ops/radius/v2106-csr-runmerge-firstk/NOTES.md', encoding='utf-8').read()
for i, ln in enumerate(t.split('\n'), 1):
    if "'" in ln:
        print(i, '|', ln[:200])
