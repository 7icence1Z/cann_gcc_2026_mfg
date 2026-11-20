# -*- coding: utf-8 -*-
"""把 kProbe 声明挪进 CORE-BEGIN..CORE-END 段内（hostsim 只抽取该段编译）。"""
import io
from pathlib import Path

for name in ('v70-probeB', 'v72-probefilled', 'v73-probeX'):
    k = Path('ops/radius') / name / 'op_kernel' / 'radius.cpp'
    s = io.open(k, encoding='utf-8').read()
    lines = s.split('\n')
    decl = [l for l in lines if l.startswith('constexpr int64_t kProbe')]
    assert len(decl) == 1, (name, decl)
    lines = [l for l in lines if not l.startswith('constexpr int64_t kProbe')]
    idx = next(i for i, l in enumerate(lines) if 'CORE-BEGIN' in l)
    lines.insert(idx + 1, decl[0])
    io.open(k, 'w', encoding='utf-8', newline='\n').write('\n'.join(lines))
    print(name, 'kProbe -> line', idx + 2)
