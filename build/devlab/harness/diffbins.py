import sys, struct

def load(p):
    b = open(p, 'rb').read()
    n = len(b) // 8
    return list(struct.unpack('<%dq' % n, b[:n * 8])), len(b)

ref, lb1 = load(sys.argv[1])
got, lb2 = load(sys.argv[2])
K = int(sys.argv[3]) if len(sys.argv) > 3 else 16
print("ref bytes=%d ints=%d | got bytes=%d ints=%d" % (lb1, len(ref), lb2, len(got)))
m = min(len(ref), len(got))
bad = [i for i in range(m) if ref[i] != got[i]]
print("n_slots=%d K=%d  mismatched ints=%d" % (m // 2, K, len(bad)))
for i in bad:
    slot = i // 2
    print("  int#%-5d slot=%-4d q=%-3d k=%-2d row=%d  ref=%d got=%d" %
          (i, slot, slot // K, slot % K, i % 2, ref[i], got[i]))
if len(ref) != len(got):
    print("LENGTH MISMATCH")
