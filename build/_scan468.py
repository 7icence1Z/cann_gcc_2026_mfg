# -*- coding: utf-8 -*-
"""Scan v468 kernel/host for launch-relevant primitives (logging, sync, workspace)."""
import io

KP = r'D:\cann_gcc_2026_mfg\ops\radius\v468-mixaiv\op_kernel\radius.cpp'
HP = r'D:\cann_gcc_2026_mfg\ops\radius\v468-mixaiv\op_host\radius.cpp'

PATS = ['printf', 'PRINTF', 'DumpTensor', 'ASSERT', 'assert(', 'PipeBarrier', 'SetAtomic',
        'SyncAll', 'GetSystemCycle', 'SetSysWorkspace', 'InitGlobalMemory', 'SetSyncBaseAddr',
        'GetBlockIdx', 'GetTaskRation', 'SetFlag', 'WaitFlag', 'GetTilingData']

s = io.open(KP, encoding='utf-8', errors='replace').read()
lines = s.split('\n')
print('kernel bytes=%d lines=%d' % (len(s), len(lines)))
for k in PATS:
    hits = [i + 1 for i, l in enumerate(lines) if k in l]
    if hits:
        print('%-18s %3d  %s' % (k, len(hits), hits[:14]))

print('\n--- host ---')
h = io.open(HP, encoding='utf-8', errors='replace').read()
for i, l in enumerate(h.split('\n'), 1):
    t = l.strip()
    if any(k in t for k in ['SetBlockDim', 'Workspace', 'GetCoreNum', 'printf', 'LOG',
                            'GetAttr', 'SetTilingKey', 'AddTilingData']):
        print('%4d %s' % (i, t[:160]))
