"""生成 v283-rowonly：保留真实 row0，只把 row1 全写 -2（单独读 A）。"""
import os, shutil, hashlib

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v282-lastquarter')
DST = os.path.join(ROOT, 'ops', 'radius', 'v283-rowonly')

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
    if '// [v282] 末区探针' in ln:
        i0 = n
        break
assert i0 is not None and i0 > 150, ('注释锚点异常', i0)

# if (probe) { 的起止
i1 = None
for n in range(i0, len(lines)):
    if lines[n].strip() == 'if (probe) {':
        i1 = n
        break
assert i1 is not None

i2 = None                    # for 的闭括号（8 空格）
for n in range(i1, i1 + 30):
    if lines[n] == '        }':
        i2 = n
        break
assert i2 is not None
assert lines[i2 + 1] == '    }', ('if 闭括号异常', repr(lines[i2 + 1]))

new_block = [
    '    // [v283] 只量 row0 轴：命中槽照旧写 i、空槽照旧写 -1（**row0 一个字都不改**），',
    '    //        只把 row1 全部写成 -2（`-2 ∉ [-1,n) ∪ [-1,m)` ⇒ 永久不命中）。',
    '    // ★ [v283] 单独读出 A（第 98 炮）：p = A/(2E) ≤ 0.5。',
    '    //   已知 v218 `A + B = 1.425E`、A,B ≤ E ⇒ 只推出 **A ≥ 0.425E**；A 本身从没单独测过。',
    '    //   与 v274-hoccupied 的关键差别：v274 把 row0 **全覆盖**成 i（连 golden 没填的槽也写 i），',
    '    //   量的是"填充槽里的 row0 命中率"；本发保留我们自己的空槽 -1，量的是**逐槽一致率**。',
    '    //   预登记：0.500(a=1.000) ⇒ row0 轴满分，缺口 100% 在 row1，row0/掩码封存；',
    '    //           0.450(a=0.900) ⇒ 空槽掩码约 10% 不符；',
    '    //           0.325(a=0.650) ⇒ 与 v274 同值，我们的 -1 与 golden 的空槽几乎不重合。',
    '    //   硬判据：读数 > 0.5 ⇒ 设计被违反（row1 竟然命中），整发作废。',
    '    if (probe) {',
    '        for (int64_t c = 0; c < k; ++c) {',
    '            o1[slot + c] = -2;',
    '        }',
    '    }',
]
lines[i0:i2 + 2] = new_block

new_text = '\n'.join(lines)
assert '\r' not in new_text
assert 'lastQuarter' not in new_text, '还有 lastQuarter 残留'
assert new_text.count('o1[slot + c] = -2;') == 1
# row0 的真实写法必须还在：C6 的 -1 与命中的 i
assert 'o0[slot + c] = -1;' in new_text, 'C6 空槽写法丢了'
assert 'o0[slot + cnt] = i;' in new_text, '命中写 i 丢了'
assert 'o0[slot + c] =' not in new_text.split('if (probe) {')[1], '探针里还在写 o0！'

open(kpath, 'wb').write(new_text.encode('utf-8'))
print('kernel bytes =', len(new_text.encode('utf-8')))
print('kernel md5   =', hashlib.md5(new_text.encode('utf-8')).hexdigest())
print('lines', orig_n, '->', len(lines))
start = i0
for n in range(start - 3, min(start + 18, len(lines))):
    print('%4d %s' % (n + 1, lines[n]))
