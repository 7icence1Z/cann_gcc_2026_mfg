
# -*- coding: utf-8 -*-
import os, re
ROOT = r'D:\cann_gcc_2026_mfg'
kf = os.path.join(ROOT,'ops','radius','v2114-c6-csr-true','op_kernel','radius.cpp')
NL = chr(10)
src = open(kf,'rb').read().decode('utf-8')
lines = src.split(NL)
out = []; cntA = cntB = cntC = cntD = 0; i = 0
while i < len(lines):
    ln = lines[i]
    nxt = lines[i+1] if i+1 < len(lines) else ''
    if ln.strip() == 'if (kW) {':
        ind = ln[:len(ln)-len(ln.lstrip())]
        ind2 = nxt[:len(nxt)-len(nxt.lstrip())]
        body = None; kind = None
        m2 = re.search(r'u\.row32\[\(uint32_t\)\((\w+) \* kk8\)\]', nxt)
        if m2 and 'DataCopyPad(gST[' in nxt:
            body = ['RADIUS_ROWSCAL(a.o1, (int64_t)qi * kk, u.row32, (int64_t)' + m2.group(1) + ' * kk8, kk);']
            kind = 'A'
        elif 'DataCopyPad(gST[' in nxt and 'u.row32, {1u' in nxt:
            body = ['RADIUS_ROWSCAL(a.o1, slot, u.row32, 0, kk);']; kind = 'B'
        elif 'uint64_t nh = 0;' in nxt:
            body = ['for (int32_t r2 = 0; r2 < nb; ++r2) {',
                    'RADIUS_ROWSCAL(a.o0, (q0 + tb + r2) * kk, u.row32, (int64_t)r2 * kk8, kk);',
                    '}']
            kind = 'C'
        elif 'rowB = (rowB / qa) * qa;' in nxt:
            body = ['// [v2114] kScal：o1 行已在阶段 5 逐命中标量写回，本阶段无批量可压实']
            kind = 'D'
        if body is not None:
            out.append(ind + 'if (kW && kScal) {')
            for b in body:
                out.append(ind2 + b)
            out.append(ind + '} else if (kW) {')
            if kind == 'A': cntA += 1
            elif kind == 'B': cntB += 1
            elif kind == 'C': cntC += 1
            else: cntD += 1
            i += 1
            continue
    out.append(ln); i += 1
if (cntA, cntB, cntC, cntD) != (2, 2, 1, 1):
    raise SystemExit('sites (A,B,C,D)=(%d,%d,%d,%d) != (2,2,1,1)' % (cntA, cntB, cntC, cntD))
src = NL.join(out)
print('  sites ok A=%d B=%d C=%d D=%d' % (cntA, cntB, cntC, cntD))

lines = src.split(NL)
out = []; npb = 0
for ln in lines:
    s = ln.strip()
    if s.startswith('DataCopyPad(gST[') and 'gST[(uint32_t)(qi * rst)]' in s:
        ind = ln[:len(ln)-len(ln.lstrip())]
        out.append(ind + 'RPAD((int64_t)qi * (int64_t)rst * 4, (int64_t)rst * 4);')
        npb += 1
    if s.startswith('DataCopyPad(gO0[') or s.startswith('DataCopyPad(gO1[(uint32_t)((q0 + tb) * kk)]'):
        ind = ln[:len(ln)-len(ln.lstrip())]
        out.append(ind + 'RPAD((int64_t)(q0 + tb) * (int64_t)kk * 8, (int64_t)nb * (int64_t)kk8 * 8);')
        npb += 1
    out.append(ln)
src = NL.join(out)
print('  probes %d' % npb)
open(kf,'wb').write(src.encode('utf-8'))
print('P4 ok bytes=%d' % len(src.encode('utf-8')))
