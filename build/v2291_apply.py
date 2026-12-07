import io, sys

PKG = r'D:\cann_gcc_2026_mfg\ops\radius\v2291-c5-flatq3\op_kernel\radius.cpp'
SNIP = r'D:\cann_gcc_2026_mfg\build\v2291_snip.txt'

core = io.open(PKG, encoding='utf-8', newline='').read()
snip = io.open(SNIP, encoding='utf-8', newline='').read()
if not snip.endswith('\n'):
    snip += '\n'

lines = core.split('\n')
i0 = None
for i, l in enumerate(lines):
    if l.startswith('// ===== [v2291]'):
        i0 = i
        break
assert i0 is not None, 'old v2291 block start not found'
i1 = None
for j in range(i0, min(i0 + 400, len(lines))):
    if lines[j].startswith('template <int DD, bool FP16, class SyncFn>'):
        i1 = j
        break
assert i1 is not None, 'template line after v2291 block not found'

old = '\n'.join(lines[i0:i1])
new = snip
assert 'RadiusFlatQ3' in old and 'RadiusFlq3' not in old
out = core[:core.index(old)] + new + core[core.index(old) + len(old):]
assert out.count('bool RadiusFlatQ3(const RadiusCoreArgs &a)') == 1
assert out.count('if (RadiusFlatQ3(a)) { return true; }') == 1
for anchor in ('spNmax = RadiusSortCalib<DD>(u, spPbase, u.sramp, u.off8, spLeg96);',
               'spOK = spCal && (al64 <= spNmax);',
               'const bool qsArm = qsWant && spCal && (spLeg96 != 0);',
               'RadiusSortPoolG<DD>(u, spPbase, al, u.sramp, u.off8);'):
    assert out.count(anchor) == 1, 'INJ anchor count %d: %s' % (out.count(anchor), anchor)
b = out.encode('utf-8')
assert b'\r\n' not in b, 'CRLF produced'
assert not b.startswith(b'\xef\xbb\xbf'), 'BOM produced'
io.open(PKG, 'w', encoding='utf-8', newline='').write(out)
print('old_block_bytes=%d new_block_bytes=%d core_bytes=%d' % (len(old.encode('utf-8')), len(new.encode('utf-8')), len(b)))
