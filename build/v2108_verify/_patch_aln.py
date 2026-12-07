import io, os
F = os.path.join('ops', 'radius', 'v2108-c6-csr-unlock', 'op_kernel', 'radius.cpp')
with io.open(F, encoding='utf-8', newline='') as f:
    src = f.read()
lines = src.split('\n')
G1 = 'reinterpret_cast<__gm__ uint8_t *>(a.o1)'
G0 = 'reinterpret_cast<__gm__ uint8_t *>(a.o0)'
rules = [
    ('DataCopyPad(gST[(uint32_t)((qi - q0) * rst)], u.row32[', 'V2108_ALN(bH + stOff, 4ull * (uint64_t)((qi - q0) * rst));'),
    ('DataCopyPad(gST[(uint32_t)((qi - q0) * rst)], u.row32, {1u', 'V2108_ALN(bH + stOff, 4ull * (uint64_t)((qi - q0) * rst));'),
    ('DataCopyPad(u.row32, gST[(uint32_t)(tb * rst)],', 'V2108_ALN(bH + stOff, 4ull * (uint64_t)(tb * rst));'),
    ('DataCopyPad(gSTC[(uint32_t)(tb * rst)], u.row32,', 'V2108_ALN(b0 + stOff, 4ull * (uint64_t)(tb * rst));'),
    ('DataCopyPad(u.row32, gSTC[(uint32_t)(tb * rst)],', 'V2108_ALN(b0 + stOff, 4ull * (uint64_t)(tb * rst));'),
    ('DataCopyPad(gO1[(uint32_t)((q0 + tb) * kk)], u.row64(),', 'V2108_ALN(' + G1 + ', 8ull * (uint64_t)((q0 + tb) * kk));'),
    ('DataCopyPad(gO0[(uint32_t)((q0 + tb) * kk)], u.row64(),', 'V2108_ALN(' + G0 + ', 8ull * (uint64_t)((q0 + tb) * kk));'),
    ('DataCopyPad(gO1[(uint32_t)(qi * kk)], u.row64()[', 'V2108_ALN(' + G1 + ', 8ull * (uint64_t)(qi * kk));'),
    ('DataCopyPad(gO1[(uint32_t)slot], u.row64(),', 'V2108_ALN(' + G1 + ', 8ull * (uint64_t)slot);'),
]
out = []
cnt = {}
for ln in lines:
    hit = None
    for pat, expr in rules:
        if ln.strip().startswith(pat):
            hit = (pat, expr)
            break
    if hit is not None:
        ind = ln[:len(ln) - len(ln.lstrip())]
        out.append(ind + hit[1])
        cnt[hit[0][:36]] = cnt.get(hit[0][:36], 0) + 1
    out.append(ln)
with io.open(F, 'w', encoding='utf-8', newline='\n') as f:
    f.write('\n'.join(out))
print('inserted:', sum(cnt.values()))
for k, v in sorted(cnt.items()):
    print('  %-38s %d' % (k, v))
