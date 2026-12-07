# -*- coding: utf-8 -*-
import io

P = r'ops\radius\v2264-c3-stream\op_kernel\radius.cpp'
t = io.open(P, encoding='utf-8', newline='').read()

# 1) w1I 声明（插在 w2I 声明的前一行）
lines = t.split('\n')
idx = [i for i, l in enumerate(lines) if 'const LocalTensor<int32_t> w2I' in l]
assert len(idx) == 1, idx
if not any('const LocalTensor<int32_t> w1I' in l for l in lines):
    j = idx[0]
    # 保持缩进
    ind = lines[j][:len(lines[j]) - len(lines[j].lstrip())]
    lines.insert(j, ind + 'const LocalTensor<int32_t> w1I = w1.template ReinterpretCast<int32_t>();'
                     '   // 池命中的大容量落点')
t = '\n'.join(lines)

# 2) 删掉查询循环里重复的 kkU
dup = '            const uint32_t kkU = (uint32_t)kkI;\n'
assert t.count(dup) == 1, t.count(dup)
t = t.replace(dup, '')

io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
b = open(P, 'rb').read()
print('bytes', len(b), 'CRLF', b.count(b'\r\n'))
