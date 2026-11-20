"""生成 v286-emptycensus：探针 row0=0、row1=-1，一次同时点两族的"未填标记"数量。"""
import os, shutil, hashlib

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v284-rowevery')
DST = os.path.join(ROOT, 'ops', 'radius', 'v286-emptycensus')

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
    '    // [v286] 未填标记普查（第 101 炮）：row0 一律 0、row1 一律 -1。',
    '    //   matched = #{golden row0 == 0} + #{golden row1 == -1}，两个"未填标记族"在同一抽签里一起数。',
    '    //   世界 A（golden 今天只填了 ~46% 的槽，其余写 (-1,-1)）：',
    '    //     #{g1 == -1} ≈ 0.54E、#{g0 == 0} ≈ 0 ⇒ p = matched/(2E) ≈ 0.27；',
    '    //   世界 B（golden 填充 ~89%，未填槽留着预填 (0,0) 9.4% + (-1,-1) 1.25%）：',
    '    //     #{g0 == 0} ≈ 0.094E、#{g1 == -1} ≈ 0.0125E ⇒ p ≈ 0.053。',
    '    //   ⇒ 两世界差 5 倍，且都在同一抽签内自洽，不受跨炮噪声污染。',
    '    //   硬判据：p > 0.5 ⇒ 设计被违反，整发作废。',
    '    if (probe) {',
    '        for (int64_t c = 0; c < k; ++c) {',
    '            o0[slot + c] = 0;',
    '            o1[slot + c] = -1;',
    '        }',
    '    }',
]
lines[i0:i2 + 1] = new_block

new_text = '\n'.join(lines)
assert '\r' not in new_text
assert new_text.count('o0[slot + c] = 0;') == 1
block_txt = '\n'.join(lines[i0:i0 + 14])
assert block_txt.count('o1[slot + c] = -1;') == 1, block_txt
print('probe block lines:', len(lines[i0:i0 + 14]))
open(kpath, 'wb').write(new_text.encode('utf-8'))
b = new_text.encode('utf-8')
print('kernel bytes =', len(b))
print('kernel md5   =', hashlib.md5(b).hexdigest())
print('lines', orig_n, '->', len(lines))
