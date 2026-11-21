import io, os, shutil

src = r'ops/radius/v447-aicexport3'
dst = r'ops/radius/v448-aicexport4'
if os.path.isdir(dst):
    shutil.rmtree(dst)
shutil.copytree(src, dst)

k = os.path.join(dst, 'op_kernel', 'radius.cpp')
s = io.open(k, encoding='utf-8', errors='surrogateescape', newline='').read()

# the two mangled lines, exactly as they are on disk (LF separated)
bad = '//   \u2461 \namespace matmul { clearWorkspace } \u6869'
if bad not in s:
    idx = s.find('amespace matmul { clearWorkspace }')
    print('FALLBACK at', idx, repr(s[idx - 40: idx + 60]))
    raise SystemExit(1)

good = '//   \u2461 namespace matmul { clearWorkspace } \u6869'
s = s.replace(bad, good)
io.open(k, 'w', encoding='utf-8', errors='surrogateescape', newline='').write(s)

lines = s.split('\n')
print('lines', len(lines))
print('broken-comment lines:', [i + 1 for i, L in enumerate(lines) if L.startswith('amespace')])
print('clearWorkspace defs:', s.count('inline void clearWorkspace'))
print('radprobe open/close:', s.count('namespace radprobe {'), s.count('}  // namespace radprobe'))
print('brace balance:', s.count('{') - s.count('}'))
print('usings:', s.count('using namespace AscendC;'))
print('--- L94-102 ---')
for L in lines[93:102]:
    print('  ', L)
