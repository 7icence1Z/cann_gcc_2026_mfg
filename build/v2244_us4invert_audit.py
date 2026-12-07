# -*- coding: utf-8 -*-
# [v2244] 结构审计：① 与母包的差异**只应**落在 3 个锚点；② 移植过来的块与 v2237 的**代码行**逐字相同。
import difflib
import io
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def rd(p):
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        return f.read()


def code_only(s):
    return [ln.rstrip() for ln in s.split('\n')
            if ln.strip() and not ln.lstrip().startswith('//')]


m = rd(os.path.join(ROOT, 'ops/radius/v2242-us4-floor/op_kernel/radius.cpp'))
c = rd(os.path.join(ROOT, 'ops/radius/v2244-us4-combo/op_kernel/radius.cpp'))

ml, cl = m.split('\n'), c.split('\n')
print('母包行数 %d / 合包行数 %d（差 %+d）' % (len(ml), len(cl), len(cl) - len(ml)))

sm = difflib.SequenceMatcher(None, ml, cl, autojunk=False)
raw = [op for op in sm.get_opcodes() if op[0] != 'equal']
# difflib 会把一处整体替换拆成几块（中间夹的 `PipeBarrier<PIPE_V>();` / `}` 两侧相同）。
# 逻辑块 = 相邻差异块之间间隔 <= 4 行等值行就合并。
hunks = []
for op in raw:
    if hunks and op[1] - hunks[-1][2] <= 4:
        p = hunks[-1]
        hunks[-1] = ('replace', p[1], op[2], p[3], op[4])
    else:
        hunks.append(op)
add = sum(b2 - b1 for _, _, b1, _, b2 in hunks)
rem = sum(a2 - a1 for _, a1, a2, _, _ in hunks)
print('原始差异块 %d 个 ⇒ 合并为逻辑块 %d 个；母包侧删除 %d 行、合包侧新增 %d 行'
      % (len(raw), len(hunks), rem, add))
for i, (tag, a1, a2, b1, b2) in enumerate(hunks, 1):
    print('  [%d] %-7s 母包 L%d-%d → 合包 L%d-%d' % (i, tag, a1 + 1, a2, b1 + 1, b2))

# ① 逻辑差异块必须恰好 3 个 = H1 / H0 注释 / H2
if len(hunks) != 3:
    raise SystemExit('[WARN] 逻辑差异块不是 3 个')

# ② 移植块（掩码铺设段）与 v2237 **代码行**逐字相同（注释允许不同）
MK = '//   ===== [v2244 · 从 v2237 移植]'
MK7 = '//   ===== [v2237 · 唯一变量]'
assert c.count(MK) == 1 and m.count(MK7) == 0


def block(src, mark):
    i = src.index(mark)
    j = src.index('mkc = ixs[2u * spw];', i) + len('mkc = ixs[2u * spw];')
    return src[i:j]


b44 = code_only(block(c, MK))
b37 = code_only(block(rd(os.path.join(ROOT, 'ops/radius/v2237-us4-d3gmask-nosync/op_kernel/radius.cpp')), MK7))
print('移植块代码行：combo %d 行 / v2237 %d 行' % (len(b44), len(b37)))
if b44 != b37:
    for x in difflib.unified_diff(b37, b44, 'v2237', 'v2244', lineterm='', n=1):
        print('   ', x)
    raise SystemExit('[FATAL] 移植块与 v2237 的代码行不一致')
print('移植块代码行逐字相同 ✓')

# ③ 静态红线
for name, s in (('combo kernel', c),):
    assert 'K_MAX_SHAPE_DIM' not in s
    assert 'PRINTF' not in s and 'getenv' not in s
    assert s.count('\r\n') == 0
    print('%s：K_MAX_SHAPE_DIM=0 / banned=0 / CRLF=0 ✓' % name)
print('RESULT: AUDIT OK')
