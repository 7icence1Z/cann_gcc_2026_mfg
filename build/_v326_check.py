# -*- coding: utf-8 -*-
# [v326] 落码后自检：换行/条件编译配平/向量 API 是否被 RADIUS_IOMODE 挡住
import io, re, sys, hashlib
sys.stdout.reconfigure(encoding='utf-8')

P = r'ops\radius\v326-vecgate\op_kernel\radius.cpp'
new = io.open(P, 'rb').read()
print('字节数 =', len(new))
print('CRLF   =', new.count(b'\r\n'), ' 裸CR =', new.count(b'\r'))
txt = new.decode('utf-8')
lines = txt.split('\n')
print('行数   =', len(lines))
ctrl = [c for c in txt if ord(c) < 0x20 and c not in '\n\t']
print('控制字符 =', len(ctrl))

# 条件编译深度 + 哪些行落在 RADIUS_IOMODE 之外
depth = 0
guard = []          # 当前每条 #ifndef RADIUS_IOMODE 的起始行
bad = []
vecstart = None
for i, ln in enumerate(lines, 1):
    s = ln.strip()
    if re.match(r'#\s*ifndef\s+RADIUS_IOMODE', s):
        guard.append(i)
        if vecstart is None:
            vecstart = i
        continue
    if re.match(r'#\s*if', s):
        depth += 1
        continue
    if re.match(r'#\s*endif', s):
        if guard and depth == 0:
            guard.pop()
        else:
            depth -= 1
        continue
    for api in ('DataCopy(', 'Gather(', 'WholeReduceMax(', 'Duplicate(', 'PipeBarrier<',
                'SetFlag<', 'WaitFlag<', 'LocalTensor<', 'GlobalTensor<', 'TPosition::',
                'Adds(', 'Muls(', 'Maxs(', 'Mins(', 'using namespace AscendC'):
        if api in ln and not guard:
            bad.append((i, api, s[:70]))
print('ifndef RADIUS_IOMODE 起于第', vecstart, '行；之后未被包住的向量 API 行数 =', len(bad))
for b in bad[:20]:
    print('   !', b)

# 关键锚点
for pat in ('RadiusVecGateScan<DD>(a, qs0', 'VEC_CH  = 2048', 'constexpr int64_t VEC_QB',
            'gg.GetValue((uint32_t)(rb * 2 + 1))', 'RadiusPut(a.o0, a.o1, slot + cnt[q]'):
    hits = [i for i, ln in enumerate(lines, 1) if pat in ln]
    print('锚点 %-42s -> %s' % (pat[:42], hits))
print('md5 =', hashlib.md5(new).hexdigest())
