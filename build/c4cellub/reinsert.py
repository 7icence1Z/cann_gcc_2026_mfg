import io, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PKG  = os.path.join(ROOT, 'ops', 'radius', 'v2599-c4cellub')
K    = os.path.join(PKG, 'op_kernel', 'radius.cpp')
SNIP = os.path.join(ROOT, 'build', 'c4cellub', 'snippet_ub2d.hpp')

snip_lines = io.open(SNIP, encoding='utf-8', newline='').read().rstrip('\n').split('\n')
assert not any('\r' in l for l in snip_lines)
text = io.open(K, encoding='utf-8', newline='').read()
assert '\r' not in text
lines = text.split('\n')

# 1) 摘掉上一轮的实现块：从标记行删到 `struct RadiusCellUB {` 之前
start = None
for i, ln in enumerate(lines):
    if ln.startswith('// ===== [v2599-c4cellub]'):
        start = i; break
if start is not None:
    end = None
    for i in range(start, len(lines)):
        if lines[i].startswith('struct RadiusCellUB {'):
            end = i; break
    assert end is not None, 'block end anchor not found'
    del lines[start:end]

# 2) 摘掉分发行
lines = [ln for ln in lines if 'RadiusCellUB2D<2, false>(args_)' not in ln]
assert not any('RadiusCellUB2D' in ln for ln in lines), 'leftover RadiusCellUB2D'

# 3) 插到 `struct RadiusCellUB {` 之前（该点已在 Cast(int64<-int32) 本地桩之后）
anchor = None
for i, ln in enumerate(lines):
    if ln.startswith('struct RadiusCellUB {'):
        anchor = i; break
assert anchor is not None, 'RadiusCellUB anchor not found'
hook = None
for i, ln in enumerate(lines):
    if 'if (RadiusGlobalCSR<2, false>(args_, DevSyncAll{})) { return; }' in ln:
        hook = i; break
assert hook is not None, 'CSR<2> dispatch line not found'
indent = lines[hook][:len(lines[hook]) - len(lines[hook].lstrip())]
disp = indent + 'if (RadiusCub2DOn && RadiusCellUB2D<2, false>(args_)) { return; }'

out = []
for i, ln in enumerate(lines):
    if i == anchor:
        out.extend(snip_lines)
        out.append('')
    if i == hook:
        out.append(disp)
    out.append(ln)

new = '\n'.join(out)
assert '\r' not in new
io.open(K, 'w', encoding='utf-8', newline='\n').write(new)

tot = 0
for rel in ['op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h',
            'op_host/radius.cpp', 'op_kernel/radius.cpp']:
    p = os.path.join(PKG, rel); b = os.path.getsize(p); tot += b
    print('%-34s %8d B  CRLF=%d' % (rel, b, io.open(p, 'rb').read().count(b'\r\n')))
print('4-file total = %d B (limit 395264)' % tot)
print('lines = %d   impl@%d  dispatch@%d' % (len(new.split('\n')), anchor, hook + len(snip_lines) + 2))
