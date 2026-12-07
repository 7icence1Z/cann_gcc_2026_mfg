import io, hashlib, sys

P = r'ops\radius\v930-bulk\op_kernel\radius.cpp'
src = io.open(P, encoding='utf-8', newline='').read()
assert '\r' not in src
lines = src.split('\n')
n0 = len('\n'.join(lines).encode('utf-8'))

def find(pred, start=0, what=''):
    for i in range(start, len(lines)):
        if pred(lines[i]):
            return i
    raise SystemExit('anchor not found: ' + what)

# ---------- 1) 替换 ExactSub 整块 ----------
i0 = find(lambda l: '// ===== [v930 · 唯一机制变量] 查询子格' in l, 0, 'v930 header')
i1 = find(lambda l: l.startswith('template<int DD, bool FP16>'), i0, 'group template')
# 回退到 ExactSub 的收尾 '}'
j = i1 - 1
while lines[j].strip() != '}':
    j -= 1
i1 = j + 1          # 独占
newblk = io.open(r'build\v930_block.txt', encoding='utf-8', newline='').read().rstrip('\n').split('\n')
lines[i0:i1] = newblk

# ---------- 2) group 的 clamp 循环 -> 共用函数 ----------
i = find(lambda l: '// ===== [v839 · 机制一]' in l, 0, 'v839 comment')
jz = find(lambda l: 'Maxs(v,u.plane(d),lo[d],al);' in l, i, 'group Maxs')
assert 'for (int d=0' in lines[jz-2], lines[jz-2]
k = find(lambda l: l.strip() == 'else   { Mul(u.dist,u.work,u.work,al); }', jz, 'group else')
assert lines[k+1].strip() == 'PipeBarrier<PIPE_V>();', lines[k+1]
assert lines[k+2].strip() == '}', lines[k+2]
lines[i:k+3] = ['        // [v930] 点到盒 clamp 距离（v839 机制一原样，抽成函数与子表路径共用）。',
                '        RadiusCellClamp<DD>(u,lo,hi,al);']

# ---------- 3) RadiusCellExact 入口：lo0 / sId ----------
a0 = find(lambda l: l.strip().startswith('int first, int nq, int used, int lo0 = 0,'), 0, 'sig')
assert lines[a0+1].strip() == 'int kq0 = 0, int kq1 = -1) {', lines[a0+1]
a1 = find(lambda l: l.strip().startswith('int count = u.counts.GetValue(q);'), a0, 'count')
lines[a0:a1+1] = [
    '                                      int first, int nq, int used, int lo0 = 0,',
    '                                      int sId = -1) {',
    '    const int al = (used+63)&~63;',
    '    int pending = 0;',
    '    for (int q=0; q<nq; ++q) {',
    '        // [v930] 子表路径：q 只在自己的八分格里被复核（表基址 lo0=`packet`、sId=八分格号）。',
    '        if (sId >= 0 && (int)u.sub.GetValue((uint32_t)q) != sId) { continue; }',
    '        int count = u.counts.GetValue(q);',
]

# ---------- 4) 去掉 group 的 md 三行（改传 lo/hi） ----------
m0 = find(lambda l: '// [v930] 子格中点（包围盒每维二分）' in l, 0, 'md comment')
assert 'md2' in lines[m0+3], lines[m0+3]
del lines[m0:m0+4]

# ---------- 5) 调用点 ----------
c0 = find(lambda l: 'RadiusCellExactSub<DD>' in l, 0, 'call')
lines[c0] = '            if (!RadiusCellExactSub<DD>(a,u,epoch,first,nq,used,lo,hi)) { break; }'

out = '\n'.join(lines)
assert '\r' not in out
io.open(P, 'w', encoding='utf-8', newline='\n').write(out)
b = io.open(P, 'rb').read()
print('bytes %d (was %d, net %+d vs cap 134104 => %s)' % (len(b), n0, len(b) - 134104, 'OK' if len(b) <= 134104 else 'OVER'))
print('CRLF', b.count(b'\r\n'), 'LF', b.count(b'\n'))
print('md5', hashlib.md5(b).hexdigest().upper())
