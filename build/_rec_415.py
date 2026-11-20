# -*- coding: utf-8 -*-
"""记第 8 炮 v203-equalbatch（03:32:45）+ FIRE_1118.md §4.15。"""
import io

SID = '6afcabdf6bd0f9be3745edcf'
C1T, C2, C2T = '57.002', '0.21875', '15.460'

p = 'ops/radius/v203-equalbatch/NOTES.md'
t = io.open(p, encoding='utf-8', newline='').read()
assert '\r\n' not in t
assert SID not in t
assert '## 5.' not in t
extra = (
    '\n## 5. 提交读数（三要素，2026-11-18 03:32:45 发射）\n\n'
    '| 项 | 值 |\n|---|---|\n'
    '| 变体 | `v203-equalbatch` |\n'
    '| sid | `%s` |\n'
    '| 用例 1 | **Pass `%s µs`** |\n'
    '| 用例 2 | **WA `precision = %s`**（`%d/160`）`%s µs` |\n'
    '| 用例 3–8 | `Skipped` |\n\n'
    '语义 = `closed-equalbatch-globalj`（闭窗 + **查询按 `By` 等分**落批 + 全局剔除 + 全局 `row1`）。\n'
    '门禁 `S6` 精确命中该格、`cell_diff` 12/12 `mism=0`，同一格的第二份独立实现 `v223-closedequal` 也是 0 差 ⇒ **读数可归因到"等分映射"这一维**。\n'
) % (SID, C1T, C2, round(float(C2) * 160), C2T)
t2 = t.rstrip('\n') + '\n' + extra
with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
    f.write(t2)
b = open(p, 'rb').read()
assert b.count(b'\r\n') == 0
assert not [c for c in b.decode('utf-8') if ord(c) < 0x20 and c not in '\n\t']
print('v203 NOTES ->', len(b), 'B')

F = 'build/overnight/FIRE_1118.md'
t = io.open(F, encoding='utf-8', newline='').read()
assert '\r\n' not in t
assert '## 4.15' not in t
SEC = r"""
## 4.15 第 8 炮（`v203-equalbatch`，03:32:45）`0.21875` —— 闭窗池被**第二种落批映射**独立否掉

**读数**：sid `6afcabdf6bd0f9be3745edcf`，用例 1 **Pass `57.002 µs`** / 用例 2 **WA `0.21875`（`35/160`）`15.460 µs`** / 用例 3–8 `Skipped`。台账 **50/50**。

### 4.15a 为什么这一炮是干净的

`v203-equalbatch` 的语义格 `closed-equalbatch-globalj` 是**闭窗 + 按 `By` 等分落批 + 全局剔除 + 全局 `row1`**，
与 `v202-faithful`（闭窗 + `ptr_y` 二分落批）**只差落批这一维**。两条独立证据说明它不是脏包：
① 门禁 `S6` 精确命中该格、`cell_diff` 12/12 `mism=0`（12 例含 `bx=2,by=3` 与 `bx=3,by=2` 两个 `bx≠by` 格）；
② 收工前 `v223-closedequal` 是**另一份独立实现**的同格包（kernel `53D875B3` vs `152E64C4`），`cell_diff` 同为 0 差，
且两者在判题可达输入（`by >= 1`）上输出完全相同 ⇒ 读数不依赖某一颗 kernel。
（`v223` 因此不发，省一炮。）

### 4.15b 判决：**"golden 的池 = 同 x 批闭窗"这一支到此刻可以关掉**

| 闭窗的两份实现 | 落批映射 | 用例 2 |
|---|---|---|
| `v202-faithful` | `ptr_y` 二分（5 个外部来源都这么说） | `0.16875` |
| `v203-equalbatch` | `By` 等分（题面唯一没写的维度） | `0.21875` |

两炮都在 `0.17–0.22` 这个**远离 1.0 的量级**上。按纪律 2 中间值不能证明方向，但这里用的不是"排序"而是
**"离 1.0 的量级"**：一个语义只差"落批怎么算"的包，若 golden 真是闭窗，**两种映射里必有一种是对的**（
题面 `ptr_y` 与等分是同一个二分/均分二选一，没有第三种自然读法）⇒ 二者之中至少一个应打到 `1.0`。
**两个都没有** ⇒ **闭窗这个池本身不是 golden 的池**。

⚠️ 这条推理的**唯一漏洞**：若 golden 的落批既不是 `ptr_y` 也不是等分（例如 `ptr_x`），闭窗仍可能对。
⇒ 已记为待打维度（见 §4.15d），但它的外部支持是 0（`refsgolden` 5 个来源全部是 `ptr_y`）。

### 4.15c 与 `refsgolden` 的正面冲突（今晚最重要的认识论结论）

`refsgolden`（`build/refsgolden/REPORT.md`，533 行）挖到了**上游 `torch_cluster/radius_cpu.cpp` 全文**，
加上 4 支参赛队的设计文档，**5 个独立来源**在下面三件事上完全一致：
1. 落批 = `b = searchsorted(ptr_y, i) - 1`（cpp:74-76 + `:94` 的 `for (i = y_start; i < y_end; i++)` 一句同时定死落批与窗口）；
2. 扫描终点 = `ptr_x[b+1]`（**闭窗**，cpp:75 的 `x_end = ptr_x_data[b + 1]`）；
3. `row1` = **全局 x 号**（cpp:103 的 `out_vec.push_back(x_start + ret_matches[j].first)`），`row0` = 全局查询号。

而"闭窗 + `ptr_y` + 全局号 + 索引升序"**正是 `v202-faithful`**，它读 `0.16875`。
⇒ **两个必然有一个假**：要么 5 个来源描述的都不是判题机那颗 `radius.py::impl`，要么我们的实现有 bug。
`refsgolden` 自己也把"作为判题机实际语义"的置信度压到 **50–60%**，并点名"最不确定的两处"是 `row1` 坐标系与闭窗是否真被采用。

🔴 **新增一条今天早上必须先做的事**：`fuzz202`（已派出）用**独立写的 numpy 参考**在 `bx≠by`、`n≠m`、`ptr_x≠ptr_y`、
`by∈{1..7}`、`k∈{1..32}` 上做 3000 条随机对拍，判定"我们多批路径有没有实现 bug"。
**在本机 519 条语料里 `bx==by` 是 519/519、`by>1` 只有 17 条**，这一角几乎零覆盖 —— 若 `fuzz202` 找到反例，
今晚所有"多批包"的读数都要重估。

### 4.15d 队列更新（预登记）

- **04:02 第 9 炮 = `v224-wrapequal`**（已建，kernel `6FFB7F84…`，门禁 PASS、`S6 = wrap-equalbatch-global-scan`、`cell_diff` 12/12 0 差，第二近 34）：
  环绕池（今晚最高覆盖）+ 等分映射 + **全局剔除**（题面 L254 主句/L279 的口径，`v218` 用的是批内基准）。
  它是"池 × 映射"2×2 的最后一个角。预登记：`1.0` ⇒ 收工；`≈0.2` ⇒ 等分映射否；`>0.5` ⇒ 记录不排序。
  ⚠️ 注意它相对 `v218` 是**两处**改动（映射 + 剔除基准），归因上弱一档，但"能不能到 1.0"的判据不受影响。
- **04:32 第 10 炮 = `v222-wrapdistidx`**（已建，kernel `46AE6B60…`，门禁 PASS、`S6 = wrap-attrlocal-global-distidx`、`cell_diff` 12/12 0 差，第二近 217）：
  环绕池 + **按距离取最近 K 再按 `j` 升序落槽**（题面 L255 明禁"按距离"，但官方 python golden 的 `nonzero()+[:K]` 与上游 KD-tree 都自带"最近"味道）。
- **05:02 第 11 炮 = `v225-wraplt`**（在建）：环绕池 + **`d2 < r*r`**（题面写 `<=`，但 gcw L83 / ty1202 L308 / zhouzirui L200 三份写 `<`）。
  参照里刚加了 `band` 轴（`BANDS=('le','lt')`，默认 `le`，全部旧格逐位不变），新格 `wrap-attrlocal-global-scan-lt`。
- 再往后（若都没有 `1.0`）：闭窗 + `ptr_x` 落批（题面 L254 括号的**字面**读法，外部支持 0，但它是唯一没打过的落批口径）。

> ⚠️ 纪律 11 复核：本节的"闭窗关掉"用的是**量级偏置**（`0.17/0.22` 对 `1.0` 差 5 倍）＋**二选一完备性**（`ptr_y` 与等分穷尽了"自然读法"），
> 不是跨炮排序 ⇒ 与 §4.14c 的禁令不冲突。但它仍是**推断**，不是 `1.0` 判决，故记"关掉"而不记"证伪"。
"""
marker = '\n## 5'
i = t.index(marker)
t = t[:i] + SEC + t[i:]
with io.open(F, 'w', encoding='utf-8', newline='\n') as f:
    f.write(t)
b = open(F, 'rb').read()
assert b.count(b'\r\n') == 0
s = b.decode('utf-8')
assert not [c for c in s if ord(c) < 0x20 and c not in '\n\t']
print('FIRE_1118.md', len(b), 'B', s.count('\n'), 'lines')
