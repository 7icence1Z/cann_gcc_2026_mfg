import io, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(ROOT)          # build/c4cellub -> repo root
PKG  = os.path.join(ROOT, 'ops', 'radius', 'v2599-c4cellub')
K    = os.path.join(PKG, 'op_kernel', 'radius.cpp')
SNIP = os.path.join(ROOT, 'build', 'c4cellub', 'snippet_ub2d.hpp')

text = io.open(K, encoding='utf-8', newline='').read()
assert '\r' not in text, 'package must stay LF-only'
lines = text.split('\n')

if any('RadiusCellUB2D' in ln for ln in lines):
    print('ALREADY INSERTED - abort'); sys.exit(1)

# ---- 1) 插入实现块：紧贴 `struct RadiusGridSink {` 之前 ----
anchor = None
for i, ln in enumerate(lines):
    if ln.startswith('struct RadiusGridSink {'):
        anchor = i; break
assert anchor is not None, 'RadiusGridSink anchor not found'
snip = io.open(SNIP, encoding='utf-8', newline='').read()
assert '\r' not in snip
snip_lines = snip.rstrip('\n').split('\n')

# ---- 2) 插分发：在 RadiusGlobalCSR<2,false> 调用之前 ----
hook = None
for i, ln in enumerate(lines):
    if 'if (RadiusGlobalCSR<2, false>(args_, DevSyncAll{})) { return; }' in ln:
        hook = i; break
assert hook is not None, 'CSR<2> dispatch line not found'
indent = lines[hook][:len(lines[hook]) - len(lines[hook].lstrip())]
disp = indent + 'if (RadiusCellUB2D<2, false>(args_)) { return; }'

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
    p = os.path.join(PKG, rel)
    b = os.path.getsize(p)
    tot += b
    crlf = io.open(p, 'rb').read().count(b'\r\n')
    print('%-34s %8d B  CRLF=%d' % (rel, b, crlf))
print('4-file total = %d B  (limit 395264)' % tot)
print('lines = %d  (parent 6418)' % len(new.split('\n')))
print('snippet inserted at line %d, dispatch at %d' % (anchor + 1, hook + 1 + len(snip_lines) + 1))
