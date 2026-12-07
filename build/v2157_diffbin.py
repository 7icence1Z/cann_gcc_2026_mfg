import io
import struct
import sys

name = sys.argv[1] if len(sys.argv) > 1 else 'g3-n512'
D = r'build\v2157_verify_out'
a = open(D + '\\' + name + '_A.bin', 'rb').read()
b = open(D + '\\' + name + '_B.bin', 'rb').read()
print('bytes', len(a), len(b))
n = min(len(a), len(b))
A = memoryview(a).cast('q')
B = memoryview(b).cast('q')
print('elems', len(A))
# plane 0 = first half, plane 1 = second half
half = len(A) // 2
d0 = [i for i in range(half) if A[i] != B[i]]
d1 = [i for i in range(half, len(A)) if A[i] != B[i]]
print('plane0 diffs', len(d0), 'plane1 diffs', len(d1))
for tag, d, base in (('P0', d0, 0), ('P1', d1, half)):
    if not d:
        continue
    print(tag, 'first', d[:8])
    k = 0
    for i in d[:400]:
        j = i - base
        print('  ', tag, 'idx', j, 'A', A[i], 'B', B[i])
        k += 1
        if k > 6:
            break
    # row structure guess: try to find stride from diffs
    rows = sorted(set((i - base) // (len(A) // 2 // 65536 or 1) for i in d[:50]))
    print(tag, 'min/max idx', d[0] - base, d[-1] - base)
