"""生成 v287-row1only：探针只把 row0 打成 -2，保留内核真实写出的 row1=j ⇒ p = #{g1 == our j}/(2E) = B/2。"""
import os, shutil, hashlib

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v284-rowevery')
DST = os.path.join(ROOT, 'ops', 'radius', 'v287-row1only')

os.makedirs(DST, exist_ok=True)
for dirpath, dirnames, filenames in os.walk(SRC):
    rel = os.path.relpath(dirpath, SRC)
    tgt = os.path.join(DST, rel) if rel != '.' else DST
    os.makedirs(tgt, exist_ok=True)
    for fn in filenames:
        if rel == '.' and fn == 'NOTES.md':
            continue
        shutil.copy2(os.path.join(dirpath, fn), os.path.join(tgt, fn))
print('copied ->', DST)

kpath = os.path.join(DST, 'op_kernel', 'radius.cpp')
raw = open(kpath, 'rb').read()
assert raw.count(b'\r\n') == 0, 'CRLF!'
lines = raw.decode('utf-8').split('\n')
orig_n = len(lines)

i0 = None
for n, ln in enumerate(lines):
    if '// [v284] 全槽探针' in ln:
        i0 = n
        break
assert i0 is not None and i0 > 150, ('注释锚点异常', i0)

i1 = None
for n in range(i0, len(lines)):
    if lines[n].strip() == 'if (probe) {':
        i1 = n
        break
assert i1 is not None

i2 = None
for n in range(i1, i1 + 30):
    if lines[n] == '    }' and lines[n - 1] == '        }':
        i2 = n
        break
assert i2 is not None, 'if 闭括号未找到'

new_block = [
    '    // [v287] row1-only（第 102 炮）：只把 row0 打成 -2（永不命中），row1 保留内核真实输出。',
    '    //   ⇒ matched = #{golden row1 == our j}，B = matched/E，p = B/2。',
    '    //   预登记（发射前写死）：',
    '    //     B >= 0.90 ⇒ 邻域集合/槽归属基本正确，缺口是 row0 纯值域问题；',
    '    //     0.35 <= B <= 0.65 ⇒ 与 A=0.47 同量级 ⇒ 我们的 (i,j) 只有约一半槽成对正确；',
    '    //     B <= 0.20 ⇒ 邻域集合本身就大面积错。',
    '    //   硬判据：p > 0.5 ⇒ 设计被违反，整发作废。',
    '    if (probe) {',
    '        for (int64_t c = 0; c < k; ++c) {',
    '            o0[slot + c] = -2;',
    '        }',
    '    }',
]
lines[i0:i2 + 1] = new_block

new_text = '\n'.join(lines)
assert '\r' not in new_text
block_txt = '\n'.join(lines[i0:i0 + 12])
assert block_txt.count('o0[slot + c] = -2;') == 1, block_txt
assert block_txt.count('o1[slot + c]') == 0, block_txt

open(kpath, 'wb').write(new_text.encode('utf-8'))
b = new_text.encode('utf-8')
print('kernel bytes =', len(b))
print('kernel md5   =', hashlib.md5(b).hexdigest())
print('lines', orig_n, '->', len(lines))
