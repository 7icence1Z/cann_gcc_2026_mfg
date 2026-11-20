"""生成 v291 modelcheck：row0 全槽 i + row1 全槽 -1 ⇒ 干净模型 p=0.5，异常模型 p=0.25。"""
import os, shutil, hashlib

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v284-rowevery')
DST = os.path.join(ROOT, 'ops', 'radius', 'v291-modelcheck')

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
    '    // [v291] 模型自检（第 104 炮）：row0 全槽 i，row1 全槽 -1。',
    '    //   干净模型（golden = 填充槽 (i,j) + 未填槽 (-1,-1)，空槽率 g 任意）：',
    '    //     row0 命中 = 填充槽 = g；row1 命中 = 未填槽 = 1-g ⇒ matched = E ⇒ p = 0.5（与抽签无关）。',
    '    //   异常模型（v284 的 #{g0==i} = 0.475 与 v286 的 #{g1==-1} = 0.025 同时成立）：',
    '    //     matched = (0.475 + 0.025)E = 0.5E ⇒ p = 0.25。',
    '    //   判据：p >= 0.45 ⇒ 干净模型成立，之前 0.475 ≠ 0.5 的差是抽签/口径；',
    '    //         p <= 0.30 ⇒ 异常确认：golden 在约一半**填着的**槽上 g0 != i，且 g1 != -1。',
    '    if (probe) {',
    '        for (int64_t c = 0; c < k; ++c) {',
    '            o0[slot + c] = i;',
    '            o1[slot + c] = -1;',
    '        }',
    '    }',
]
lines[i0:i2 + 1] = new_block

new_text = '\n'.join(lines)
assert '\r' not in new_text
block_txt = '\n'.join(lines[i0:i0 + 13])
assert block_txt.count('o0[slot + c] = i;') == 1, block_txt
assert block_txt.count('o1[slot + c] = -1;') == 1, block_txt

open(kpath, 'wb').write(new_text.encode('utf-8'))
b = new_text.encode('utf-8')
print('kernel bytes =', len(b))
print('kernel md5   =', hashlib.md5(b).hexdigest())
print('lines', orig_n, '->', len(lines))
