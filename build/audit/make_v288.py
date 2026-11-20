"""生成 v288-realpair：探针空操作 ⇒ 输出即内核真实 (i, j)，p = (A + B_pair)/(2E)。"""
import os, shutil, hashlib

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v284-rowevery')
DST = os.path.join(ROOT, 'ops', 'radius', 'v288-realpair')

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
    '    // [v288] 真实对（第 103 炮）：探针**不写任何东西** ⇒ 用例 2 的输出就是内核真实 (i, j)，',
    '    //   p = (A + B_pair)/(2E)，其中 B_pair = #{槽上 row0 与 row1 同时等于 golden}。',
    '    //   把它与 A = 0.4625（第 99 炮，全槽 i）和 B = 0.325（第 102 炮，只留 row1）并列：',
    '    //     p ≈ 0.47+ ⇒ B_pair ≈ A ⇒ "row0 对的那一半" 与 "成对对的那一半" 是同一批槽',
    '    //                 ⇒ 值域全对，错的那一半是"别人的数据" ⇒ 攻查询集合/槽归属；',
    '    //     p ≈ 0.40  ⇒ B_pair ≈ 0.33 ≈ B ⇒ row1 的错与 row0 无关 ⇒ 两轴独立坏；',
    '    //     p ≤ 0.25  ⇒ 成对正确率远低于两条单轴 ⇒ 两轴错在不同槽上。',
    '    //   硬判据：p > 0.5 ⇒ 说明本轮 A/B 的口径有问题（不是设计被违反），只记读数不解释。',
    '    (void)probe;  // 第 103 炮：探针故意不写任何东西，用例 2 的输出就是内核真实 (i, j)',
]
lines[i0:i2 + 1] = new_block

new_text = '\n'.join(lines)
assert '\r' not in new_text
block_txt = '\n'.join(lines[i0:i0 + 12])
assert block_txt.count('o0[slot + c]') == 0, block_txt
assert block_txt.count('o1[slot + c]') == 0, block_txt

open(kpath, 'wb').write(new_text.encode('utf-8'))
b = new_text.encode('utf-8')
print('kernel bytes =', len(b))
print('kernel md5   =', hashlib.md5(b).hexdigest())
print('lines', orig_n, '->', len(lines))
