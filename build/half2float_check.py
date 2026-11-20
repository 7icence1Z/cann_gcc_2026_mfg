import numpy as np, struct
def bits2float(b):
    return struct.unpack('<f', struct.pack('<I', b & 0xFFFFFFFF))[0]
def h2f(h):
    s = (h & 0x8000) << 16
    e = (h >> 10) & 0x1F
    m = h & 0x3FF
    if e == 0:
        if m == 0:
            return bits2float(s)
        shift = 0
        while (m & 0x400) == 0:
            m <<= 1; shift += 1
        m &= 0x3FF
        return bits2float(s | ((113 - shift) << 23) | (m << 13))
    if e == 31:
        return bits2float(s | 0x7F800000 | (m << 13))
    return bits2float(s | ((e + 112) << 23) | (m << 13))
allh = np.arange(65536, dtype=np.uint16)
ref = allh.view(np.float16).astype(np.float64)
bad = []
for h in allh:
    v = h2f(int(h))
    r = float(ref[h])
    if np.isnan(r):
        ok = np.isnan(v)
    else:
        ok = (v == r) and (np.signbit(v) == np.signbit(r) or v == 0)
    if not ok:
        bad.append((int(h), v, r))
print("mismatches:", len(bad))
for b in bad[:12]: print(b)
