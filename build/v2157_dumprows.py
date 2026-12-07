import io
import sys

name = sys.argv[1] if len(sys.argv) > 1 else 'g3-n512'
k = int(sys.argv[2]) if len(sys.argv) > 2 else 3
rows = [7, 13, 16, 0, 1]
D = r'build\v2157_verify_out'
a = open(D + '\\' + name + '_A.bin', 'rb').read()
b = open(D + '\\' + name + '_B.bin', 'rb').read()
A = memoryview(a).cast('q')
B = memoryview(b).cast('q')
half = len(A) // 2
for r in rows:
    s = r * k
    print('row %-3d A0=%s' % (r, [A[s + i] for i in range(k)]))
    print('      B0=%s' % [B[s + i] for i in range(k)])
    print('      A1=%s' % [A[half + s + i] for i in range(k)])
    print('      B1=%s' % [B[half + s + i] for i in range(k)])
