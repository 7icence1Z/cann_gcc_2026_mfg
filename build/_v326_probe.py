import re, sys

p = 'ops/radius/v326-vecgate/op_kernel/radius.cpp'
s = open(p, encoding='utf-8').read()
print('lines', s.count('\n') + 1, 'bytes', len(s.encode()))
for pat in ['Gather', 'WholeReduceMax', 'Cast', 'SetValue', 'GetValue', 'TPipe',
            'LocalTensor', 'DataCopy', 'PipeBarrier', 'SetFlag', 'Duplicate',
            'TDebug', 'CORE-END']:
    print('%-16s %d' % (pat, len(re.findall(pat, s))))
print('--- markers ---')
for i, l in enumerate(s.split('\n'), 1):
    if re.search(r'(Gather\(|WholeReduceMax|VEC_|CHUNK|TPipe|LocalTensor|DataCopy|PipeBarrier|SetFlag|Cast\(|Duplicate|CORE-END|vecon|vecgate)', l):
        print('%5d %s' % (i, l[:160]))
