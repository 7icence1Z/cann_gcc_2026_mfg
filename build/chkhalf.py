import numpy as np, struct
def bits_to_float(u):
    return struct.unpack("<f", struct.pack("<I", u & 0xFFFFFFFF))[0]
def h2f(h):
    s = ((h & 0x8000) << 16) & 0xFFFFFFFF
    e = (h >> 10) & 0x1F
    m = h & 0x3FF
    if e == 0:
        if m == 0:
            return bits_to_float(s)
        shift = 0
        while (m & 0x400) == 0:
            m <<= 1; shift += 1
        m &= 0x3FF
        return bits_to_float(s | ((113 - shift) << 23) | (m << 13))
    if e == 31:
        return bits_to_float(s | 0x7F800000 | (m << 13))
    return bits_to_float(s | ((e + 112) << 23) | (m << 13))

hs = np.arange(65536, dtype=np.uint16)
ref = hs.view(np.float16).astype(np.float32)
bad = 0; first = []
for h in range(65536):
    got = h2f(h)
    want = float(ref[h])
    gn = got != got; wn = want != want
    if gn or wn:
        if not (gn and wn): bad += 1; first.append((h, got, want)); 
        continue
    if got != want:
        bad += 1
        if len(first) < 5: first.append((h, got, want))
print("mismatches:", bad, "/ 65536")
for f in first[:5]: print("  h=0x%04X got=%r want=%r" % f)
