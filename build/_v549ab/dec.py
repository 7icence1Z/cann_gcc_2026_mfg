import struct
import sys

p = sys.argv[1]
tag = sys.argv[2]
b = open(p, "rb").read()
n = len(b) // 8
v = struct.unpack("<%dq" % n, b)
print("==", tag, "bytes", len(b), "int64", n)
if tag.startswith("w1"):
    print("  bid  s0.q0-s0.q1   row0[a0,b0)      s1.q0-s1.q1   row1.b1   a.n")
    for bid in range(20):
        s = bid * 8
        print("  %02d  [%6d,%6d)  [%8d,%8d)  [%3d,%3d)  %8d  %6d"
              % (bid, v[s], v[s + 1], v[s + 2], v[s + 3], v[s + 4], v[s + 5], v[s + 6], v[s + 7]))
    print("  (尾部 sanity: 160..175)", list(v[160:176]))
else:
    print("  dense 进臂计数 o0[600+bid]:", list(v[600:620]))
    print("  gate  进臂计数 o0[700+bid]:", list(v[700:720]))
    print("  head aut: ", list(v[0:8]))
