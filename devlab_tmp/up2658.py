# -*- coding: utf-8 -*-
"""Upload _up2658_parts/pN.bin to /workspace/run_9502/up2658/pN and assemble src2658q2x."""
import base64
import importlib.util
import pathlib
import sys

spec = importlib.util.spec_from_file_location('cli', 'build/devlab_cli_1206.py')
cli = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cli)

parts = sorted(pathlib.Path('devlab_tmp/_up2658_parts').glob('p*.bin'),
               key=lambda p: int(p.stem[1:]))
print('parts', [p.name for p in parts])
for p in parts:
    raw = p.read_bytes()
    res = cli.call('/put', 'POST', {'path': '/workspace/run_9502/up2658/' + p.name,
                                    'b64': base64.b64encode(raw).decode('ascii')})
    print(p.name, len(raw), str(res)[:80])
