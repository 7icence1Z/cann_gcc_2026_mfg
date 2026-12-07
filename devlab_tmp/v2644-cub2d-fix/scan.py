import io
import sys

p = sys.argv[1]
lo = int(sys.argv[2])
hi = int(sys.argv[3])
pats = sys.argv[4].split(',')
L = io.open(p, encoding='utf-8').read().split('\n')
for i in range(lo - 1, min(hi, len(L))):
    s = L[i]
    if any(x in s for x in pats):
        print(i + 1, s.strip()[:160])
