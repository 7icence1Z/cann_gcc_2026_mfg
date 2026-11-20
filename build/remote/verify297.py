# -*- coding: utf-8 -*-
"""Verify that v297 gated build (probe on) == v218 except row0 shifted by px[b].

Checks
  A) probe-off-equivalent cases (xb==0 everywhere) must be byte-identical.
  B) probe-on case: row1 column identical; row0_297 == row0_218 - px[batch(i)]
     for every slot; and the number of changed slots is > 0.
"""
import io, os, sys

D = 'build/remote/v297ut'


def rd(p):
    return io.open(os.path.join(D, p), 'r', encoding='utf-8').read()


def parse_in(name):
    hdr = rd(name).split('\n')
    info = {}
    for tok in hdr[0].split():
        if '=' in tok:
            k, v = tok.split('=', 1)
            info[k] = v
    arr = {}
    for ln in hdr[1:]:
        if not ln.strip():
            continue
        parts = ln.split()
        arr[parts[0]] = [int(x) for x in parts[1:]]
    return info, arr


def parse_out(name):
    rows = []
    for ln in rd(name).split('\n'):
        p = ln.split()
        if len(p) == 4 and p[0] == 'SLOT':
            rows.append((int(p[1]), int(p[2]), int(p[3])))
    return rows   # (slot_idx, row0, row1)


def batch_of(i, py):
    b = 0
    while b + 1 < len(py) - 1 and py[b + 1] <= i:
        b += 1
    return b


def check_case(tag, expect_change):
    info, arr = parse_in('%s.in.297.txt' % tag)
    px, py = arr['PX'], arr['PY']
    a = parse_out('%s.out.218.txt' % tag)
    b = parse_out('%s.out.297.txt' % tag)
    k = int(info['k'])
    assert len(a) == len(b), (tag, len(a), len(b))
    same_row1 = sum(1 for x, y in zip(a, b) if x[2] == y[2])
    d0_ok = d0_bad = 0
    changed = 0
    for (s, r0a, r1a), (s2, r0b, r1b) in zip(a, b):
        assert s == s2
        i = s // k
        b_ = batch_of(i, py)
        pred = r0a - px[b_] if r0a != -1 else -1
        if r0b == pred:
            d0_ok += 1
        else:
            d0_bad += 1
        if r0a != r0b:
            changed += 1
    tag_ok = (d0_bad == 0) and (same_row1 == len(a)) and ((changed > 0) == expect_change)
    print('%-12s slots=%3d row1_same=%3d row0_pred_ok=%3d bad=%d changed=%3d  px=%s py=%s  => %s'
          % (tag, len(a), same_row1, d0_ok, d0_bad, changed, px, py,
             'PASS' if tag_ok else 'FAIL'))
    return tag_ok


print('=== A) xb==0 cases: probe must be a no-op (byte identical) ===')
ok = True
for t in ('x1y2_bn2', 'x2y1_bn2'):
    a = rd('%s.out.218.txt' % t)
    b = rd('%s.out.297.txt' % t)
    eq = a == b
    print('%-12s identical=%s' % (t, eq))
    ok = ok and eq

print('')
print('=== B) multi-batch case: row0 shifted by px[batch], row1 untouched ===')
ok = check_case('big_bn16', True) and ok

print('')
print('RESULT:', 'PASS' if ok else 'FAIL')
sys.exit(0 if ok else 1)
