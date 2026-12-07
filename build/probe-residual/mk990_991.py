# -*- coding: utf-8 -*-
# v990-probe-cellload2x / v991-probe-cellbar2x generator (from v940-c2vec, pristine copy each)
import io, os, shutil, hashlib

REPO = os.path.abspath('./')
SRC = os.path.join(REPO, 'ops', 'radius', 'v940-c2vec')
BASE_MD5 = '3FDCDA816CE866E4E122719D2524F237'
base = io.open(os.path.join(SRC, 'op_kernel', 'radius.cpp'), 'r', encoding='utf-8', newline='').read()
assert hashlib.md5(base.encode('utf-8')).hexdigest().upper() == BASE_MD5
assert '\r' not in base

# 0-based line indices verified against v940 (1-based 1637 / 1642 / 1655)
LOAD_L  = 1636   # RadiusCellLoad(u,a.x,st,len) inside RadiusCellGroup
OPEN_L  = 1641   # "for (int d=0; d<DD; ++d) {"  of the box-distance barrel
CLOSE_L = 1654   # CompareScalar(u.mask,u.dist,a.r2,...) end of the barrel

lines = base.split('\n')
assert lines[LOAD_L].strip() == 'RadiusCellLoad<DD,FP16>(u,a.x,st,len);', lines[LOAD_L]
assert lines[OPEN_L].strip() == 'for (int d=0; d<DD; ++d) {', lines[OPEN_L]
assert lines[CLOSE_L].strip() == 'CompareScalar(u.mask,u.dist,a.r2,CMPMODE::LE,al);', lines[CLOSE_L]

def build(kind):
    out, used = [], [False, False]
    for i, s in enumerate(lines):
        if kind == 'load' and i == LOAD_L:
            out.append('        // [v990 \u00b7 \u552f\u4e00\u53d8\u91cf] GM\u2192UB \u88c5\u8f7d\u6bb5\u5e42\u7b49\u518d\u8dd1\u4e00\u904d\uff08\u540c\u6e90\u540c\u5b9e\u5730\uff0c\u9010\u4f4d\u5b9a\u7b49\uff09')
            out.append('        for (int rep=0; rep<2; ++rep) { RadiusCellLoad<DD,FP16>(u,a.x,st,len); }')
            used[0] = True
            continue
        if kind == 'bar' and i == OPEN_L:
            out.append('        // [v991 \u00b7 \u552f\u4e00\u53d8\u91cf] \u76d2\u8ddd\u79bb\u7b97\u672f\u6876\uff08\u542b Adds/CompareScalar\uff09\u5e42\u7b49\u518d\u8dd1\u4e00\u904d\uff1bGatherMask \u4e0d\u5728\u6876\u5185')
            out.append('        for (int rep=0; rep<2; ++rep) {')
            out.append(s)
            used[0] = True
            continue
        out.append(s)
        if kind == 'bar' and i == CLOSE_L:
            out.append('        }')
            used[1] = True
    assert all(used) if kind == 'bar' else used[0], (kind, used)
    return '\n'.join(out)

SPECS = [
    ('v990-probe-cellload2x', 'load',
     'GM\u2192UB \u88c5\u8f7d\u6bb5\uff08`RadiusCellGroup` L1637 \u7684 `RadiusCellLoad`\uff09\u5e42\u7b49\u518d\u8dd1 1 \u904d'),
    ('v991-probe-cellbar2x', 'bar',
     '\u76d2\u8ddd\u79bb\u7b97\u672f\u6876\uff08`RadiusCellGroup` L1642\u2013L1655\uff1a9 \u6761\u7b97\u672f + `Adds` + `CompareScalar`\uff0cDD=2 \u5171 11 \u6761\uff09\u5e42\u7b49\u518d\u8dd1 1 \u904d'),
]

for name, kind, what in SPECS:
    dst = os.path.join(REPO, 'ops', 'radius', name)
    assert not os.path.exists(dst), dst
    shutil.copytree(SRC, dst)
    new = build(kind)
    assert '\r' not in new
    bad = [c for c in new if ord(c) < 0x20 and c not in '\n\t']
    assert not bad, bad
    io.open(os.path.join(dst, 'op_kernel', 'radius.cpp'), 'w', encoding='utf-8', newline='\n').write(new)
    b = io.open(os.path.join(dst, 'op_kernel', 'radius.cpp'), 'rb').read()
    n = len(b) - len(base.encode('utf-8'))
    print(name, 'bytes', len(b), 'delta', n, 'md5', hashlib.md5(b).hexdigest().upper(), 'what=', what)
