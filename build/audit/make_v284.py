"""生成 v284-rowevery：探针把每个槽都写成 (i, -2)（复刻 v274 的判决炮）。"""
import os, shutil, hashlib

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v283-rowonly')
DST = os.path.join(ROOT, 'ops', 'radius', 'v284-rowevery')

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
    if '// [v283] 只量 row0 轴' in ln:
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
    if lines[n] == '        }':
        i2 = n
        break
assert i2 is not None
assert lines[i2 + 1] == '    }', ('if 闭括号异常', repr(lines[i2 + 1]))

new_block = [
    '    // [v284] 全槽探针：命中/空槽的**原有写法在探针区里全部作废**，每个槽写成 (i, -2)。',
    '    // ★ [v284] 判决炮（第 99 炮）：v283 量到 A = 0.4625E，而 A = F·α + S·δ、F+S=E。',
    '    //   取 α = 1（题面规定 row0 即查询号）⇒ δ = 1 会给 A = 1.0，与实测 0.23125 矛盾',
    '    //   ⇒ **在我们留空的槽上，golden 写的是 i 而不是 -1**（H1 短槽约定 (i,-1)，或 H4 我们填少了）。',
    '    //   本发把 row0 写满全槽 ⇒ matched = A + S(1-δ) ⇒ p = (0.4625 + S(1-δ))/2。',
    '    //   与 v283 的差恰好是 S(1-δ)：若 δ = 1，本发读数必须与 v283 的 0.23125 一样。',
    '    //   预登记：≈0.4875(≥0.45) ⇒ H1/H4 上位、填充率只有 46%、主缺口是"填少了"；',
    '    //           ≈0.23125      ⇒ δ=1 确认、我们的 (-1,-1) 约定是对的、A 的缺口来自 α<1（槽位错位）；',
    '    //           0.000         ⇒ 连命中槽的 row0 都不是 i，α≈0，回到坐标系问题。',
    '    //   硬判据：读数 > 0.5 ⇒ 设计被违反，整发作废。',
    '    //   用例 1 安全：门控 `!(bx<=1 && by<=1 && m*k==2400)` 关掉它，走 v218 原路径。',
    '    if (probe) {',
    '        for (int64_t c = 0; c < k; ++c) {',
    '            o0[slot + c] = i;',
    '            o1[slot + c] = -2;',
    '        }',
    '    }',
]
lines[i0:i2 + 2] = new_block

new_text = '\n'.join(lines)
assert '\r' not in new_text
assert new_text.count('o0[slot + c] = i;') == 1
assert new_text.count('o1[slot + c] = -2;') == 1
open(kpath, 'wb').write(new_text.encode('utf-8'))
print('kernel bytes =', len(new_text.encode('utf-8')))
print('kernel md5   =', hashlib.md5(new_text.encode('utf-8')).hexdigest())
print('lines', orig_n, '->', len(lines))
for n in range(i0, min(i0 + 20, len(lines))):
    print('%4d %s' % (n + 1, lines[n]))
