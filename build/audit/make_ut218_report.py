# -*- coding: utf-8 -*-
"""生成 build/ut218/REPORT.md：v218 内核多批语义的本地逐槽对拍报告。"""
import io
import os

OUT = 'build/ut218/REPORT.md'
os.makedirs('build/ut218', exist_ok=True)

L = []
w = L.append

w('# CPU UT 逐槽对拍报告 —— 我们自己的多批语义有没有逻辑缺陷')
w('')
w('> 2026-11-19 14:0x–14:3x。仪器：`/mnt/workspace/radius_ut`（tikicpulib / `ICPU_RUN_KF`，跑**真 kernel**）。')
w('> 变体：**`v218-wrapscan`**（`kernel_md5=b2b1d4f8aa337bfd`，15040 B）—— **probe-free**，')
w('> 因为最近十几个探针包的门是 `probe = !(bx<=1 && by<=1 && m*k==2400)`，`bx≥2` 时恒真 ⇒')
w('> **探针包在用例 2 形状下永远进不了 `if (seg)` 真路径，本地从未验过 seg/multi-batch**。')
w('> 对拍器：`build/remote/cmp218.py`（对拍 `tools/radius_ref.py` 的 69 格）。')
w('')
w('## 0. 对拍器的三层自证（先证明"我能看见"）')
w('')
w('1. **输入复现**：用 `main.cpp` 的 LCG（`g=seed*0x9E3779B97F4A7C15+1`，`nextu=%16`，`share()` 均分 ptr）')
w('   在 Python 里独立重算 `X/Y/PX/PY`，与 UT 落盘的 `.in.txt` **逐位相等** ⇒ 喂给参考实现的就是 kernel 看到的输入。')
w('2. **分辨力自检**：把参考输出改坏一个元素，计数器必须从 `(0,0)` 变成 `(1,1)`。**每一格都跑了，全 OK**。')
w('3. **有效输入**：第一版用 `r=7` 落在 `[0,16)²` 点阵 ⇒ 每个查询前 2 个候选就凑满 `k`，')
w('   六格 `closed/suffix/wrap/attr/attrlocal` **输出完全相同**（无分辨力，与"锚点尺"同一个病）。')
w('   ⇒ 改用 **`r=100`（全部点都在半径内）+ `k > 单批点数`（窗口会走空）**，让 `closed/suffix/wrap` 必然分岔。')
w('')
w('## 1. 结果：我们的内核在每一个形状上都是**唯一一格** 0 差')
w('')
w('| 用例 | shape | 0 差格数 | 命中格 | 关键分离证据 |')
w('|---|---|---|---|---|')
rows = [
    ('c2real40', 'n=1000 m=80 k=2 bx=by=2 d=2 r=7 ign=0', '6/69',
     'suffix/closed/wrap 平局', '**无分辨力**（退化输入，只用于并行自洽）'),
    ('c2real1', '同上，`bn=1`', '—', '与 bn=40 **逐元素 0 差**', '⇒ 无并行缺陷'),
    ('hardA', 'n=6 m=6 k=4 bx=by=2 r=100 ign=0', '6/69', 'wrap 族', 'non-wrap 全被否'),
    ('hardD', 'n=6 m=9 k=4 bx=2 **by=3**', '1/69', '`wrap-attrlocal-global-scan`',
     'suffix 差 3 槽 / 6 元素 ⇒ **wrap≠suffix 真被触发**'),
    ('hardE', 'd=3', '6/69', 'wrap 族', 'd=3 路径一致'),
    ('hardF', 'n=7 m=6 k=4 r=100 ign=0（px=[0,4,7] py=[0,3,6]）', '4/69', 'wrap-attrlocal ×4',
     '`wrap-pxbatch` 差 4 元素 ⇒ **batch 轴按 `ptr_y` 归属**（题面口径）'),
    ('hardH', 'bx=3 by=2', '多', 'suffix ≡ wrap（退化）', 'k 恰好由单批填满，无绕回'),
    ('hardJ0/J1', 'n=6 m=6 k=6 r=100 ign=0 / **1**', '6 / 6', 'wrap 族',
     '`filled 36 → 30` ⇒ **剔除真的生效且与参考全等**'),
    ('hardK', '**bx=1 by=3** n=6 m=9 k=4', '3/69', '`beyond-clamp-last`', '`bx==1` 的越界批处理与参考一致'),
    ('hardL', 'n=7 m=6 k=4 **ign=1**（px≠py）', '**2/69**', '**仅** `wrap-attrlocal-global-scan`（le/lt 同值）',
     '`wrap-attr-*`（全局剔除）差 6 元素 ⇒ **唯一性验证**'),
    ('hardM', 'n=9 m=7 k=5 **ign=1**', '**2/69**', '同上（独立复现）', '`attr` 差 7 元素'),
]
for r in rows:
    w('| `%s` | %s | %s | %s | %s |' % r)
w('')
w('**结论（本地可证的）**：')
w('')
w('- **零空洞**：所有用例 `sentinel_unwritten=0`（out 预填 `7777` 从不残留）⇒ 每个槽都被写过；')
w('- **零并行缺陷**：`bn=1` 与 `bn=40` 逐元素相同（v273 那一族"共享行/切点吸附"在 `m*k/bn=4` 槽 = 32 B 时不存在）；')
w('- **槽基址 = `i*K`（`slots=global`）**、**查询按 `ptr_y` 落批（`batch=py`）**、**扫描起点 `ptr_x[b]`（`start=px`）**、')
w('  **`row1` 全局号（`jframe=global`）**、**first-K 截断（`trunc=first`）** —— 全部与参考的对应轴一致，其余轴被分离否掉；')
w('- **`ignore_same` 的剔除真的在跑**（36→30 槽），且与参考**逐元素全等**。')
w('')
w('⇒ **"我们写下去的东西少了一半"这一类缺陷（空洞 / 覆盖 / 并行 / 截断方向 / 起点 / 落批）在本地没有一席之地。**')
w('')
w('## 2. 但是查出一个**我们自己的真错**：剔除基准是"批内局部号"')
w('')
w('内核 `op_kernel/radius.cpp` 的剔除谓词（`:142/150/158/166/177` 五处展开）：')
w('')
w('```cpp')
w('if (!(ignSame && ((j + c) - xb) == (i - yb)))   // 批内局部号比较')
w('```')
w('')
w('而**同一个文件第 9 行的契约注释**写的是：')
w('')
w('> C4 `ignore_same_index` 的剔除条件是 **x 的全局序号 == 查询全局序号 i**（不是批内下标）')
w('')
w('题面 `data/statements.md` **L254** 明文（并且主动警告了我们犯的那个错）：')
w('')
w('> 剔除条件 = **x 的全局序号**等于查询**全局序号 i**（同一 batch 内即 `j = i - ptr_x[b]`，')
w('> **多 batch 时批内 j 不等于批内 i**）')
w('')
w('题面 **L279** 再说一遍：「`ignore_same_index` … 跳过 `j == i` 的索引对」（默认 `False`）。')
w('')
w('**⇒ 代码与注释、与题面两处，全部矛盾；实现走的是题面点名禁止的那一支。**')
w('本机复现：`hardL`（`ign=1, px=[0,4,7], py=[0,3,6]`）我们与 `wrap-attrlocal-*` 0 差、')
w('与题面口径的 `wrap-attr-global-scan` **差 6/24 元素**。')
w('')
w('**为什么 109 炮都没发现**：`xb = seg ? px[b] : 0`、`yb = seg ? py[b] : 0`，而 `seg = (bx > 1)`；')
w('**用例 1 是 `bx=1 ⇒ xb=yb=0 ⇒ 两式代数等价** ⇒ 用例 1 对这个错**构造性盲**。')
w('用例 2 只在 `ignore_same_index = 1` 时才真正打开这一维。')
w('')
w('## 3. 修法（单变量、可证不碰用例 1）')
w('')
w('把五处 `((j + c) - xb) == (i - yb)` 改成 `(j + c) == i`，其余一字不动：')
w('')
w('- **用例 1 构造性安全**：`bx=1 ⇒ xb=yb=0` ⇒ `(j+c)-0 == i-0` ⇔ `(j+c) == i`，**逐位相同**（不是经验、是代数恒等）；')
w('- **门禁可过**：该语义在冻结的 `tools/radius_ref.py` 里有对应格 `wrap-attr-global-scan`（`excl=attr`），')
w('  不需要新增格；')
w('- **可裁决**：读数分支预登记见 §4。')
w('')
w('## 4. 预登记分支（若发 `v297-globalexcl`）')
w('')
w('| 读数（`2p`） | 判读 | 下一动作 |')
w('|---|---|---|')
w('| `≈1.2375`（与 `v288` 同量，即无变化） | 用例 2 的 `ignore_same` 是关的，或自配对从不进前 K | **永久关掉这条轴**，回到 `row0` 语义 |')
w('| `≥1.40`（明显上升） | 剔除基准确实是病根之一 | 保留；`row0` 仍是主缺口 |')
w('| `≤1.10` | golden 用的是局部号（与题面矛盾） | 回滚，并把"局部号"重新列入候选 |')
w('')
w('⚠️ 噪声垫 `±0.2`（±32 元素）⇒ 这条预登记**只能裁决大幅变化**，不是精密仪器。')
w('')
w('## 5. 仍未解决（不属本地可证范围）')
w('')
w('`row0 == i` 只有 47.5%。题面 L271 的输出契约要求 `row0 ∈ {i, -1}`，而实测 `i` 47.5% + `-1` ≈1.25%')
w('⇒ **剩下一半既不是 `i` 也不是 `-1`**，与契约冲突 ⇒ 只能是"我们的 `i` 与 golden 的 `i` 不同"或"槽↔查询对应不同"。')
w('本地 UT 无法裁决（它只能证明"我们的写是自洽忠实的"，不能证明"golden 是这一格"）。')
w('这是 109 炮里唯一还没被任何仪器碰过的硬骨头。')
w('')

txt = '\n'.join(L) + '\n'
ctrl = [c for c in txt if ord(c) < 0x20 and c not in '\n\t']
assert not ctrl, '控制字符: %r' % ctrl[:5]
assert '\r' not in txt
io.open(OUT, 'w', encoding='utf-8', newline='\n').write(txt)
print('wrote %s  %d B  %d lines' % (OUT, len(txt.encode('utf-8')), txt.count('\n')))
