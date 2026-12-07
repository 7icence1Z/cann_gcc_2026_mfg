import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import v2305_stress as T
S = T.S

exe, tc = S.build(S.PKG)
print('built', tc)
c = T.lat('dbg-c5', 4096, 1280, 6.0, 64, seed=5)
pm = T.predict(c)
print('pred:', pm, 'count:', c.x.shape, c.y.shape, 'r=', c.r, 'k=', c.k)
out = os.path.join(S.OUTD, 'dbg-c5.txt')
if not os.path.isdir(S.OUTD):
    os.makedirs(S.OUTD)
raw, err = S.ab.run(exe, c, out, S.BN)
arm, nfall, nq, vec, nsca, g, est = T.stats2(err)
print('gates:', len(g), 'arms:', len(arm), 'nfall:', nfall, 'vec:', len(vec), 'sca:', nsca)
print('est sample:', sorted(est.items())[:3], 'uniq:', set(est.values()))
print('nRes uniq:', sorted(set(v[0] for v in arm.values())) if arm else None)
print('fall uniq:', sorted(set(v[1] for v in arm.values())) if arm else None)
print('sum nq:', sum(nq.values()), 'per-core nq:', sorted(nq.items())[:6], '...', sorted(nq.items())[-6:])
ok, msg, det = S.rs.cmp_gold(raw, c)
print('cmp:', ok, det)
