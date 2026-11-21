import io, os, shutil

src = r'ops/radius/v448-aicexport4'
dst = r'ops/radius/v449-aicnodef'
if os.path.isdir(dst):
    shutil.rmtree(dst)
shutil.copytree(src, dst)

k = os.path.join(dst, 'op_kernel', 'radius.cpp')
s = io.open(k, encoding='utf-8', errors='surrogateescape', newline='').read()

a = '        radprobe::AivFill(workspace);        // [v445] '
b = '        radprobe::AivGate(workspace, out);   // [v445] AIV arm: count 0x10 after Process'
if a not in s or b not in s:
    print('MARKERS NOT FOUND', a in s, b in s)
    raise SystemExit(1)

s = s.replace('        radprobe::AivFill(workspace);        // [v445] \u586b A/B \u4e24\u7a97\uff08AIC \u4fa7\u4e0d\u518d\u6709\u4efb\u4f55\u6807\u91cf GM \u8bbf\u95ee\uff09\n',
              '        // [v449] AIV fill/gate removed: AIC \u94fe\u6761\u5355\u72ec\u6210\u4e3a\u552f\u4e00\u53d8\u91cf\n')
s = s.replace('        radprobe::AivGate(workspace, out);   // [v445] AIV arm: count 0x10 after Process\n',
              '')

io.open(k, 'w', encoding='utf-8', errors='surrogateescape', newline='\n').write(s)

t = io.open(k, encoding='utf-8', errors='surrogateescape', newline='').read()
print('AivFill call left:', t.count('AivFill(workspace)'))
print('AivGate call left:', t.count('AivGate(workspace'))
print('AicBody call left:', t.count('AicBody(workspace)'))
print('brace balance:', t.count('{') - t.count('}'))
print('--- MIX arm ---')
lines = t.split('\n')
for L in lines[1762:1775]:
    print('  ', L)
