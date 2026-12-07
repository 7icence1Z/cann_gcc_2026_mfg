import struct, sys

R = '/workspace/run_9502/reports/bench9/'
CASES = [('c1', 75, 32), ('c2', 20, 16), ('c3', 346, 64), ('c4', 2048, 64),
         ('c5', 5120, 64), ('c6', 4096, 32), ('c8', 20, 16)]
for u, m, k in CASES:
    try:
        b = open(R + u + '/ref.bin', 'rb').read()
    except IOError:
        print(u, 'missing')
        continue
    half = len(b) // 2
    row = k * 8
    if half != m * row:
        print(u, 'size mismatch half=%d m*row=%d' % (half, m * row))
        continue
    hits = []
    for i in range(m):
        off = i * row
        c = 0
        for t in range(k):
            v = struct.unpack_from('<q', b, off + t * 8)[0]
            if v >= 0:
                c += 1
            else:
                break
        hits.append(c)
    tot = sum(hits)
    nz = len([h for h in hits if h > 0])
    print('%s m=%d K=%d mean_hits=%.2f frac_full=%.3f queries_with_hits=%d/%d max=%d'
          % (u, m, k, tot / float(m), len([h for h in hits if h >= k]) / float(m), nz, m, max(hits)))
