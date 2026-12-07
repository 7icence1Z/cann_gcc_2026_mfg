import hashlib, pathlib, re
d = pathlib.Path('ops/radius/v2115-us4-floor-break')
CR = bytes([13])
tot=0
for f in ['op_host/radius.cpp','op_kernel/radius.cpp','op_kernel/radius_tiling.h','op_kernel/tiling_key_radius.h']:
    b=(d/f).read_bytes(); tot+=len(b)
    print('%-30s %7d %s CR=%d' % (f,len(b),hashlib.md5(b).hexdigest().upper(),b.count(CR)))
print('total', tot, '<399360:', tot<399360)
h=(d/'op_host/radius.cpp').read_text(encoding='utf-8'); k=(d/'op_kernel/radius.cpp').read_text(encoding='utf-8')
print('unsigned-float cast:', len(re.findall(r'\(float\)\s*\(\s*(?:unsigned|uint32_t|uint64_t)', h+k)))
print('Muls<int32_t>:', k.count('Muls<int32_t>'), 'Duplicate<int64_t>:', k.count('Duplicate<int64_t>'))
print('workspace0:', 'currentWorkspace[0] = 0;' in h)
print('Tb line:', [l.strip() for l in k.split(chr(10)) if 'const int32_t Tb' in l])
print('yy decl:', [l.strip() for l in k.split(chr(10)) if 'float yy0[' in l])