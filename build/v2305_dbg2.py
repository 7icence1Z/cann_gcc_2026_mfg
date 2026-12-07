import os, sys, re
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import numpy as np
import v2305_stress as T
S = T.S

S.INS.append((
    '    const float nxtx = slox + spx, nxty = sloy + spy;',
    '    const float nxtx = slox + spx, nxty = sloy + spy;\n'
    '    fprintf(stderr, "[FQ3BOX] bid=%d xlo=%d xhi=%d ylo=%d yhi=%d slox=%d nxtx=%d sloy=%d nxty=%d\\n",\n'
    '        (int)bid, (int)(xlo * 1000.0f), (int)(xhi * 1000.0f), (int)(ylo * 1000.0f), (int)(yhi * 1000.0f),\n'
    '        (int)(slox * 1000.0f), (int)(nxtx * 1000.0f), (int)(sloy * 1000.0f), (int)(nxty * 1000.0f));'))

exe, tc = S.build(S.PKG)
c = T.lat('dbg-c5', 4096, 1280, 6.0, 64, seed=5)
out = os.path.join(S.OUTD, 'dbg-c5.txt')
if not os.path.isdir(S.OUTD):
    os.makedirs(S.OUTD)
raw, err = S.ab.run(exe, c, out, S.BN)
y = np.asarray(c.y, dtype=np.float32)
print('true bbox  x [%.4f, %.4f]  y [%.4f, %.4f]  m=%d' %
      (y[:, 0].min(), y[:, 0].max(), y[:, 1].min(), y[:, 1].max(), y.shape[0]))
boxes = {}
for l in (err or '').split('\n'):
    if l.startswith('[FQ3BOX]'):
        d = dict(kv.split('=') for kv in l.split()[1:])
        boxes[int(d['bid'])] = {k: int(v) / 1000.0 for k, v in d.items() if k != 'bid'}
print('kernel bbox per bid (uniq):', set((b['xlo'], b['xhi'], b['ylo'], b['yhi']) for b in boxes.values()))
# 用 kernel 打印的 cell 边界 + 真查询坐标，算"应被认领"的查询数
tot = 0
for q in y.astype(np.float64):
    hit = False
    for b in boxes.values():
        if b['slox'] - 0.001 <= q[0] < b['nxtx'] - 0.001 and b['sloy'] - 0.001 <= q[1] < b['nxty'] - 0.001:
            hit = True
            break
    tot += 1 if hit else 0
print('python recompute claimed (using kernel cells):', tot, '/', len(y))
for b in sorted(boxes.items())[:10]:
    print('  bid', b[0], b[1])
