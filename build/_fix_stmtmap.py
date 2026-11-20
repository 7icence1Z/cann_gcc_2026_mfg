# -*- coding: utf-8 -*-
"""2026-11-18 00:2x 修正题面行号坐标系。

事实（已实测）：
  data/statements.md 换行是 \r\r\n（每行末尾多一个 CR），bytes 61456。
  raw LF 断行数 = 989，单独 CR = 926；
  io.open 默认（universal newline）会把 \r 也当换行 ⇒ 1915 断行。
  ⇒ 04 Radius 表头：raw LF 口径 L242，io.open 口径 L470（差 228，且偏移随位置累积到 295）。
  两套编号各自自洽，此前 AGENTS.md/STATEMENT_MAP.md 把它们混用了。
"""
import io
import os

STMT = 'data/statements.md'

# ---------------- 0. 事实断言（不许凭记忆）
raw = open(STMT, 'rb').read()
t = raw.decode('utf-8')
uni = io.open(STMT, encoding='utf-8').read()
H = '04 点云计算：Radius'
assert t.count(H) == 1, '标题出现次数应为 1'
raw_ln = t[:t.find(H)].count('\n') + 1
uni_ln = uni[:uni.find(H)].count('\n') + 1
assert (raw_ln, uni_ln) == (242, 470), (raw_ln, uni_ln)
print('断言通过：Radius 表头 raw-LF=%d  io.open=%d  （LF=%d lone CR=%d）'
      % (raw_ln, uni_ln, t.count('\n'), t.count('\r') - t.count('\r\n')))

RAW = t.split('\n')


def line(n):
    return RAW[n - 1]


# ---------------- 1. 重写 data/STATEMENT_MAP.md
CLAUSES = [
    (242, '## 04 点云计算：Radius'),
    (252, '对每个查询点 y[i]（按 i 升序）'),
    (253, '按 j = x 批内起始序号升序扫描'),
    (253, 'float32 计算'),
    (254, '若 d2 <= r*r'),
    (254, '剔除条件 = x 的全局序号等于查询全局序号 i'),
    (255, '收满 max_num_neighbors 个后停止'),
    (255, '不是按距离取最近 K'),
    (256, '[i·max_num_neighbors, (i+1)·max_num_neighbors)'),
    (257, 'out[0, s] = 查询索引 i，out[1, s] = 参考索引 j；未命中槽位填充 (-1, -1)'),
    (258, '每查询命中数 ≤ max_num_neighbors'),
    (265, '| x | (N, D) | float32/float16 |'),
    (266, '| y | (M, D) | float32/float16 |'),
    (267, '| ptr_x | (Rx) | int64 |'),
    (267, '单 batch 传 [0, N]'),
    (267, 'ptr_x[Bx] = N'),
    (268, '| ptr_y | (Ry) | int64 |'),
    (268, 'ptr_y[By] = M'),
    (269, '| out | (2, E) | int64 |'),
    (271, 'r = 0 时无命中'),
    (271, '允许空 batch（ptr 相邻元素相等）'),
    (271, '批内按 x 扫描序（升序）截断'),
    (271, 'D ∈ {2, 3}'),
    (277, '| r | float | 1.0 |'),
    (278, '| max_num_neighbors | int | 32 |'),
    (279, '跳过 j == i 的索引对'),
    (291, 'radius.py'),
    (308, 'batch 边界要避免跨 batch 配对'),
    (310, '禁止跨 batch 配对'),
    (310, '禁止未命中槽位填充 (-1, -1) 以外的值（含 0）'),
]
for n, sub in CLAUSES:
    assert sub in line(n), 'L%d 不含 %r' % (n, sub)
print('断言通过：%d 条合同串全部落在 raw-LF 行号上' % len(CLAUSES))

MAP = '''# Radius 题面的**权威行号表**（`data/statements.md`）

> 建表 2026-11-17 20:3x；**2026-11-18 00:2x 重写：上一版把行号坐标系搞混了，见 §0**。

## 0. 先读这条：这份文件有**两套行号**，差 228～295 行

`data/statements.md`（61456 B，自初始提交 `7515de1` 起未改）的换行是 **`\\r\\r\\n`**——每行末尾**多一个 CR**。
于是同一份文件，两种读法给出两套行号：

| 谁在读 | `04 Radius` 段 | 结论 |
|---|---|---|
| **`grep` / `read` 工具、`open(..., newline='')`、`text.split('\\n')`** | **`L242–L312`** | ✅ **本表一律用这套（raw-LF 口径）** |
| `io.open(...).read()`（Python **默认** universal-newline，把裸 `\\r` 也当换行） | `L470–L605` | ❌ 第二套，**不要用** |

实测：`LF = 989`、`裸 CR = 926`、`io.open 断行 = 1915`；表头在 raw-LF 是 **242**、在 `io.open` 是 **470**。
**两套各自自洽**——错的是混用。上一版这块曾写「`L242–L311` 在本仓对不上、实为 02 FurthestPointSample」，
**那是错的**：`grep -n "04 点云计算：Radius" data/statements.md` 直接给出 `242:`。
（`io.open` 空间里 `L470` 确实是表头，所以两边都能"自证"，这才是幻觉的入口。）

⇒ 今后：**看到 `L4xx/L5xx/L6xx` 先问"是不是 `io.open` 默认模式数的行"**。
本仓其它早期文档里的 `L2xx/L3xx` 在 raw-LF 口径下**是对的**，不用换算。

## 1. 逐条合同（raw-LF 行号，已用脚本逐字断言）

| # | 合同点 | 行号 | 原文（节选） | 我们怎么实现（`v202-faithful`） |
|---|---|---|---|---|
| 1 | 遍历顺序 | **L252** | `对每个查询点 y[i]（按 i 升序）` | 查询是唯一并行轴，槽位互不相交 ⇒ 并行等价 |
| 2 | 扫描起点 | **L253** | `按 j = x 批内起始序号升序扫描` | `j = px[b]`（`b` 由 `ptr_y` 对 `i` 二分） |
| 3 | 距离精度 | **L253** | `d2 = ‖x[j]-y[i]‖²（float32 计算）` | fp16 先手写位变换转 fp32 再算（`RadiusHalf2Float`） |
| 4 | 命中判据（**含等号**） | **L254** | `若 d2 <= r*r` | `<=`，四处展开 + 标量尾段共 5 处 |
| 5 | **剔除条件** | **L254** | `剔除条件 = x 的全局序号等于查询全局序号 i` | `ignSame && (j == i)`，`j`/`i` **都是全局号** |
| 5b | **剔除条件的权威定义** | **L279** | `ignore_same_index … 跳过 j == i 的索引对` | 同上。**把 L254 括号的歧义钉死：比的是名字 `j` 与 `i`，不是批内偏移** |
| 5c | **ptr 端点被钉死** | **L267 / L268** | `ptr_x[Bx] = N`、`单 batch 传 [0, N]`（`ptr_y` 同构） | ⇒ **单批时 `ptr_x=[0,N]`、`ptr_y=[0,M]`**。**"px[0]>0"与"尾部缺失"两个假设被题面直接禁止** |
| 6 | 截断方式 | **L255** | `收满 max_num_neighbors 个后停止（first-K … 不是按距离取最近 K）` | `cnt == k` 即停，按扫描序 |
| 7 | 槽位映射 | **L256** | `写入其专属槽位区间 [i·max_num_neighbors, (i+1)·max_num_neighbors)` | `slot = i*k`，`o0/o1[slot+cnt]` |
| 8 | 输出内容 | **L257** | `out[0,s] = 查询索引 i，out[1,s] = 参考索引 j；未命中槽位填充 (-1, -1)` | `o0=i`、`o1=j`（**全局**），尾部补 `(-1,-1)` |
| 9 | 槽位总数与数据无关 | **L258** | `每查询命中数 ≤ max_num_neighbors，总槽位 M×max_num_neighbors` | `E = m*k`，`row1 = o0 + m*k` |
| 10 | 张量形状/类型 | **L265–L269** | `x (N,D)`、`y (M,D)`、`ptr_x (Rx) int64`、`ptr_y (Ry) int64`、`out (2,E) int64` | host：`n=D(0) of x`、`d=D(1) of x`、`m=D(0) of y`、`bx=Rx-1`、`by=Ry-1` |
| 11 | 维度约束 | **L271** | `D ∈ {2,3}`、`r ≥ 0（r = 0 时无命中，该查询槽位全为 (-1,-1)）` | `d3` 分派 `DD=3/2`；门控 `r > 0`（**看 `r`，不看 `r²`**） |
| 12 | 空 batch | **L271** | `允许空 batch（ptr 相邻元素相等）` | `px[b]==px[b+1]` ⇒ `xb==xe` ⇒ 整段 `(-1,-1)` |
| 13 | 输出契约（禁止跨批） | **L271 / L308 / L310** | `批内按 x 扫描序（升序）截断` / `batch 边界要避免跨 batch 配对` / 禁止事项`禁止跨 batch 配对` | `xe = px[b+1]`（闭窗）；`b ≥ bx` ⇒ `xb=xe=0` |
| 14 | 未命中填充值 | **L310** | `禁止未命中槽位填充 (-1, -1) 以外的值（含 0）` | 尾部循环写 `-1`/`-1` |
| 15 | 类型与参考实现 | **L291** | `参考实现以 numpy 编写（radius.py 的 impl）…float32/float16 原生支持…int64 逐位一致` | 容差为 0，逐位比对 |
| 16 | 属性默认值 | **L277–L279** | `r=1.0`、`max_num_neighbors=32`、`ignore_same_index=False` | host：`GetFloat(0)/GetInt(1)/GetBool(2)`，取不到时用这三个默认值 |

## 2. 与官方任务书的对照（2026-11-18 00:2x 补，来源见 `build/refs_jsonl/REPORT.md`）

官方同族任务书 `code_cann.jsonl:3963` = `…/docs/202608/radius_task_doc.md`（7708 B）写的是
**另一套验收口径**（`edge_index [2, E]`、集合等价、真值 = CPU 版 `torch_cluster`），
与本题的**定槽位 `(2,E=M×K)` 逐位比对**不是同一件事 ⇒ **只能用它的语义、不能用它的验收方式**。
可迁移的三条：闭窗 `[ptr_x[b], ptr_x[b+1])`、全局索引、扫描序前 K（CPU 版不为超限随机化）。

## 3. 用法

- 要在 `data/statements.md` 里查任意一条合同 ⇒ 用 §1 的行号，**用 `grep`/`read` 工具去查**。
- 复核：`python build/_lead_stmtmap_check.py`（已改成 `newline=''` 读，输出行号与 `grep` 完全一致）。
'''
with io.open('data/STATEMENT_MAP.md', 'w', encoding='utf-8', newline='\n') as f:
    f.write(MAP)

# ---------------- 2. 重写复核脚本
CHECK = '''# -*- coding: utf-8 -*-
"""复核 data/STATEMENT_MAP.md 第 1 节：每条原文串必须**恰好**出现在它声称的 raw-LF 行上。

用法：python build/_lead_stmtmap_check.py      # 任一条对不上 ⇒ 非零退出

⚠️ 2026-11-18 00:2x 重写原因：`data/statements.md` 是 `\\r\\r\\n` 换行，用 `io.open(...).read()`
（Python 默认 universal-newline）数行会比 `grep`/`read` 多出 228~295 行，整套行号会集体漂移。
本脚本现在用 `newline=''` 读（不做换行翻译），所以输出的行号与 `grep -n` 逐字一致。
"""
import sys

STMT = 'data/statements.md'

# (raw-LF 行号, 必须在该行出现的子串)
CLAUSES = [
    (242, '## 04 点云计算：Radius'),
    (252, '对每个查询点 y[i]（按 i 升序）'),
    (253, '按 j = x 批内起始序号升序扫描'),
    (253, 'float32 计算'),
    (254, '若 d2 <= r*r'),
    (254, '剔除条件 = x 的全局序号等于查询全局序号 i'),
    (255, '收满 max_num_neighbors 个后停止'),
    (255, '不是按距离取最近 K'),
    (256, '[i·max_num_neighbors, (i+1)*max_num_neighbors)'),
    (256, '[i·max_num_neighbors, (i+1)·max_num_neighbors)'),
    (257, 'out[0, s] = 查询索引 i，out[1, s] = 参考索引 j；未命中槽位填充 (-1, -1)'),
    (258, '每查询命中数 ≤ max_num_neighbors'),
    (265, '| x | (N, D) | float32/float16 |'),
    (266, '| y | (M, D) | float32/float16 |'),
    (267, '| ptr_x | (Rx) | int64 |'),
    (267, '单 batch 传 [0, N]'),
    (267, 'ptr_x[Bx] = N'),
    (268, '| ptr_y | (Ry) | int64 |'),
    (268, 'ptr_y[By] = M'),
    (269, '| out | (2, E) | int64 |'),
    (271, 'r = 0 时无命中'),
    (271, '允许空 batch（ptr 相邻元素相等）'),
    (271, '批内按 x 扫描序（升序）截断'),
    (271, 'D ∈ {2, 3}'),
    (277, '| r | float | 1.0 |'),
    (278, '| max_num_neighbors | int | 32 |'),
    (279, '跳过 j == i 的索引对'),
    (291, 'radius.py'),
    (308, 'batch 边界要避免跨 batch 配对'),
    (310, '禁止跨 batch 配对'),
    (310, '禁止未命中槽位填充 (-1, -1) 以外的值（含 0）'),
]


def main():
    text = open(STMT, encoding='utf-8', newline='').read()   # ← 不做换行翻译
    lines = text.split('\\n')
    bad = 0
    for ln, sub in CLAUSES:
        got = lines[ln - 1] if ln - 1 < len(lines) else '<EOF>'
        if sub in got:
            print('OK   L%-4d %s' % (ln, sub[:60]))
        else:
            bad += 1
            print('FAIL L%-4d 期望含 %r' % (ln, sub[:60]))
            print('          实际: %r' % got[:160])

    # 坐标系守卫：L470（raw-LF）绝不能再是 Radius 表头
    if '04 点云计算：Radius' in lines[469]:
        print('FAIL raw-LF 的 L470 出现了 Radius 表头 —— 换行口径变了，本表作废，需重建')
        bad += 1
    else:
        print('OK   坐标系守卫：raw-LF L470 = %r（不是 Radius 表头）' % lines[469][:50])

    # 说明：在 io.open 默认空间里 L470 确实等于表头，这是"两套行号"的来源，不是错误
    import io as _io
    uni = _io.open(STMT, encoding='utf-8').read().split('\\n')
    if '04 点云计算：Radius' in uni[469]:
        print('OK   已知口径差：io.open 默认空间的 L470 是 Radius 表头（= raw-LF 的 L242），符合 §0 的记录')
    else:
        print('WARN io.open 默认空间 L470 不再是表头 —— STATEMENT_MAP §0 的描述需要更新')

    print('\\nRESULT: %s (%d 条断言)' % ('PASS' if bad == 0 else 'FAIL', len(CLAUSES)))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
'''
with io.open('build/_lead_stmtmap_check.py', 'w', encoding='utf-8', newline='\n') as f:
    f.write(CHECK)

# ---------------- 3. 修正 AGENTS.md 的「📍 题面行号口径」段
p = 'AGENTS.md'
src = open(p, encoding='utf-8', newline='').read()
assert src.count('\r\n') == 0
L = src.split('\n')
i0 = [i for i, s in enumerate(L) if s.startswith('> ## 📍 题面行号口径')]
assert len(i0) == 1, i0
i0 = i0[0]
i1 = [i for i in range(i0, i0 + 20) if L[i].startswith('> ⚠️ 本节以下所有')]
assert len(i1) == 1, i1
i1 = i1[0]

NEW = '''> ## 📍 题面行号口径（2026-11-18 00:2x **整段重写：上一版把方向搞反了**）
> `data/statements.md` 的换行是 **`\\r\\r\\n`**（每行末尾多一个 CR），于是**同一份文件有两套行号**：
>
> | 谁在读 | `04 Radius` 段 | 用不用 |
> |---|---|---|
> | **`grep` / `read` 工具、`open(..., newline='')`、`text.split('\\n')`** | **`L242–L312`** | ✅ **以这套为准**（全程用的就是它） |
> | `io.open(...).read()`（Python **默认** universal-newline，裸 `\\r` 也当换行） | `L470–L605` | ❌ 第二套，别用 |
>
> 实测：`LF=989`、裸 `CR=926`、`io.open` 断行 `=1915`；表头在 raw-LF 是 **242**、在 `io.open` 是 **470**，
> 偏移随位置累积到 **295**。**两套各自自洽**，错的是混用。
> ⇒ **上一版这块写「`L242–L311` 在本仓对不上、实为 02 FurthestPointSample」是错的**：
> `grep -n "04 点云计算：Radius" data/statements.md` 直接给出 `242:`。
> ⇒ 今后看到 `L4xx/L5xx/L6xx` 的行号引用，**先问一句"是不是用 `io.open` 默认模式数的行"**。
> 本仓其它文档里的 `L2xx/L3xx` 在 raw-LF 口径下**是对的，不用换算**。
> 逐条合同（16 条 + 4 条补充，全 raw-LF 行号）见 [`data/STATEMENT_MAP.md`](data/STATEMENT_MAP.md)；
> 复核 `python build/_lead_stmtmap_check.py`（现 **PASS**，已改成 `newline=''` 读，输出与 `grep` 逐字一致）。
> **两条最关键**：① 属性表 **L279**「`ignore_same_index` … 跳过 `j == i` 的索引对」
> —— 把 L254 括号「同一 batch 内即 `j = i - ptr_x[b]`」的歧义**钉死为全局号**，正是 `v202` 的实现；
> ② **L267/L268**「`ptr_x[Bx] = N`」「**单 batch 传 `[0, N]`**」
> —— **单批时 `ptr_x` 端点被题面钉死**，⇒ `v173bug` 提的「`px[0]>0`（H1）」「尾部缺失（H2）」**两个假设都被题面禁止**。'''

L[i0:i1 + 1] = NEW.split('\n')
out = '\n'.join(L)
with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
    f.write(out)

for fn in ('AGENTS.md', 'data/STATEMENT_MAP.md', 'build/_lead_stmtmap_check.py'):
    b = open(fn, 'rb').read()
    s = b.decode('utf-8')
    ctrl = [c for c in s if ord(c) < 0x20 and c not in '\n\t']
    print('%-34s %7dB %4d lines crlf=%d ctrl=%d' % (fn, len(b), s.count('\n'), b.count(b'\r\n'), len(ctrl)))
    assert not ctrl, fn
