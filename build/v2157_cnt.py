import io
import sys

name = sys.argv[1] if len(sys.argv) > 1 else 'c6-q1'
k = int(sys.argv[2]) if len(sys.argv) > 2 else 5
D = r'build\v2157_verify_out'
a = open(D + '\\' + name + '_A.bin', 'rb').read()
b = open(D + '\\' + name + '_B.bin', 'rb').read()
A = memoryview(a).cast('q')
B = memoryview(b).cast('q')
half = len(A) // 2
rows = half // k


def counts(P, o):
    c = []
    for r in range(rows):
        s = o + r * k
        n = 0
        for i in range(k):
            if P[s + i] != -1:
                n += 1
        c.append(n)
    return c


ca = counts(A, 0)
cb = counts(B, 0)
diff = [r for r in range(rows) if ca[r] != cb[r]]
print('rows', rows, 'count diffs', len(diff))
print('A counts(freq)', {v: ca.count(v) for v in range(k + 1)})
print('B counts(freq)', {v: cb.count(v) for v in range(k + 1)})
print('first diffs', diff[:12])
for r in diff[:8]:
    print('  r=%d A=%d B=%d' % (r, ca[r], cb[r]))
# hypothesis: B count for row r equals A count of row r+1 / r-1 ?
for off in (-2, -1, 1, 2):
    ok = sum(1 for r in range(rows) if 0 <= r + off < rows and cb[r] == ca[r + off])
    print('  shift %+d matches %d/%d' % (off, ok, rows))
# hypothesis: value plane B row r first slot (id) -> compare with A counts indexed by that value
match = 0
tot = 0
for r in range(rows):
    s = r * k
    v = B[s]
    if v >= 0 and v < rows:
        tot += 1
        if cb[r] == ca[v]:
            match += 1
print('  B count == A count at index B.value : %d/%d' % (match, tot))
