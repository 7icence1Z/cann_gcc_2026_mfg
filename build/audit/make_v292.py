"""生成 v292 batchbase：row0 全槽写 i + yb（yb = 该查询 y-批的 py[b]），row1 保持真实 j。

单变量 vs v288（真实输出）：只有 o0 的值不同（i -> i + yb）。
单变量 vs v291（row0=i, row1=-1）：两处不同，但 v292 的 row1 是真实值（v288 已测过的那条路）。
"""
import os, shutil, hashlib

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v291-modelcheck')
DST = os.path.join(ROOT, 'ops', 'radius', 'v292-batchbase')

if os.path.isdir(DST):
    shutil.rmtree(DST)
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
    if '// [v291] 模型自检' in ln:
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
    '    // [v292] 批基址检验（第 105 炮）：o0 = i + yb，row1 保持真实 j。',
    '    //   yb = 本查询所属 y-批的 py[b]（单批时恒 0）。与 v288（真实输出，row0 = i）只差 o0 的值。',
    '    //   预登记：p >= 0.85 ⇒ golden 的 row0 = i + py[b]（批 0 退化成 i，故用例 1 构造性安全）；',
    '    //          p <= 0.45 ⇒ 该支否掉 ⇒ 下一发换 i + xb（px[b] 复制粘贴错）。',
    '    if (probe) {',
    '        for (int64_t c = 0; c < k; ++c) {',
    '            o0[slot + c] = i + yb;',
    '        }',
    '    }',
]
lines[i0:i2 + 1] = new_block

new_text = '\n'.join(lines)
assert '\r' not in new_text
block_txt = '\n'.join(lines[i0:i0 + len(new_block)])
assert block_txt.count('o0[slot + c] = i + yb;') == 1, block_txt
assert 'o1[slot + c]' not in block_txt, block_txt
assert 'yb' in lines[i0 + 6] or 'yb' in block_txt

open(kpath, 'wb').write(new_text.encode('utf-8'))
b = new_text.encode('utf-8')
print('kernel bytes =', len(b))
print('kernel md5   =', hashlib.md5(b).hexdigest())
print('lines', orig_n, '->', len(lines))
