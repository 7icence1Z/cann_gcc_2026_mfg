# -*- coding: utf-8 -*-
"""记第 12 炮（v224-wrapequal）读数：NOTES §5 + FIRE §4.19 + 台账三件套。"""
import io
import subprocess
import sys

SID = '6afcc8026bd0f9be37694f14'
C1 = '54.901'
C2 = '0.29375'
US2 = '14.190'

# ---------- 1) 包 NOTES §5 ----------
P = 'ops/radius/v224-wrapequal/NOTES.md'
t = io.open(P, encoding='utf-8', newline='').read()
assert '\r\n' not in t
assert '## §5' not in t and '## 5.' not in t, 'NOTES 已有 §5'

sec = """
---

## §5 提交读数（2026-11-18 05:32:48，真机判题）

| 项 | 值 |
|---|---|
| sid | `@SID@` |
| 用例 1 | **Pass `@C1@ µs`**（tbest 9.163 µs ⇒ 约 6.0×，本夜最慢的一炮） |
| 用例 2 | **WA `precision = @C2@`（`94/160`）`@US2@ µs`** |
| 用例 3–8 | `Skipped`（索引类输出只有 `precision == 1.0` 算 Pass） |
| 结论 | **等分落批 `b = i·by/m` 没有被判题机采用**：读数 `0.29375` 是本夜环绕族的最低值，落在 `v218`（`0.7125`）与 `v169`（`0.50625`）之下。 |

### 5.1 这一炮的语义位置（必须一起读，否则会误读归因）

本包相对 `v218` **不是严格单变量**：它同时带了 `v230` 的"剔除改全局号 `j == i`"（`v224` 是在 `v230` 之后造的底座）。
但那一维在判题用例上**近乎死代码**：

- `v169`（全局号剔除关着）与 `v185`（全局号剔除开着）在用例 2 上只差 `0.006`；
- ⇒ 自配对 `x[i] ↔ y[i]` 在用例 2 上几乎不落在半径内 ⇒ 剔除判据换不换都读不出差别。

因此本炮的实际自变量仍是**一条**：查询 → x 批的映射规则（`searchsorted(ptr_y, i) - 1` → `i·by/m`）。
读数 `0.29375` 只能得出结论"**判题机不是等分落批**"，它与"落批用 `ptr_y`"或"落批用 `ptr_x`"都相容
（`v226` 的 `pxbatch` 读 `0.40625`，本夜的三条落批规则中 `ptr_y` 一族读数最高）。

### 5.2 读数口径警告

按 `build/overnight/VOID_1118.md`（§2 有算术证明）：用例 2 每次提交的 golden 数据/形状不同
（`v218` 与 `v219/v221/v222` 在同一填充集合下互相矛盾，只有"换数据"能自洽），
因此 **`0.7125 > 0.29375` 这个方向不许当"`ptr_y` 比等分更正确"的证据**；本炮唯一可判决的读数是"它不是 `1.0`"。
下列两条是与 `E` 无关的硬界（只在本炮"我方填满"前提下成立，见 VOID §1）：`p ≤ f_g ≤ 1`、`p ≥ f_g/2 = 0.4969`。
本炮读出 `0.29375 < 0.4969` ⇒ 本炮在判题机上**没有填满槽位**（或 §1 的计分模型不成立）
⇒ 这条读数又一次落进 `VOID_1118.md` §2 那张矛盾表，**不参与语义排序**。
"""

sec = (sec.replace('@SID@', SID).replace('@C1@', C1).replace('@C2@', C2)
          .replace('@US2@', US2))
assert '@' not in sec.split('## §5')[1][:200], 'unreplaced token'
with io.open(P, 'w', encoding='utf-8', newline='\n') as f:
    f.write(t.rstrip('\n') + '\n' + sec)
b = open(P, 'rb').read()
assert b.count(b'\r\n') == 0
assert not [c for c in b.decode('utf-8') if ord(c) < 0x20 and c not in '\n\t']
print('v224 NOTES ->', len(b), 'B')

# ---------- 2) FIRE_1118.md §4.19 ----------
P2 = 'build/overnight/FIRE_1118.md'
t2 = io.open(P2, encoding='utf-8', newline='').read()
assert '\r\n' not in t2 and '### §4.19' not in t2
sec2 = """
---

### §4.19 第 12 炮（`v224-wrapequal`，2026-11-18 05:32:48）：`precision = 0.29375` ⇒ **等分落批被否**

| 项 | 值 |
|---|---|
| sid | `6afcc8026bd0f9be37694f14` |
| 用例 1 | **Pass `54.901 µs`**（本夜最慢；tbest 9.163，约 6.0×） |
| 用例 2 | **WA `0.29375`（`94/160`）`14.190 µs`** |
| 用例 3–8 | `Skipped` |
| 语义格 | `wrap-equalbatch-global-scan`（`S6` 唯一命中、`cell_diff` 12/12 `mism=0`） |
| 唯一实际自变量 | 查询 → x 批映射：`searchsorted(ptr_y,i)-1` → `i·by/m` |
| 附带变量 | 剔除式同时用上了 `v230` 的全局号 `j == i`（**近乎死代码**，`v169` vs `v185` 只差 `0.006`） |

**判决**：`0.29375` 是环绕族的最低值。三条落批规则的实测排序（`ptr_y` `0.7125` > `px` `0.40625` > 等分 `0.29375`）
里，等分垫底 ⇒ **判题机的落批不是均分**（`AGENTS.md` §0.2 那条"按查询区间均分落批"的机制被否掉；
那条机制本来也只是事后拟合，`hypstart` 已把它压到 `f₀ ≤ 4.4%`）。

⚠️ **按 `build/overnight/VOID_1118.md` 的规矩，上段那个"排序"只作记录、不作证据**：
`0.29375 < f_g/2 = 0.4969` 说明本炮在判题机上没填满槽位，或者 §1 的计分模型不成立；
两种情形下中间值都不可跨炮比较。本炮唯一稳的读数是"**它不是 1.0**"。

⇔ **第 13 炮（≥ `06:02:48`）= `v232-nextstart`**（已交付并门禁 `PASS`：kernel md5 `680F020D…`、16142 B、
`S6 = wrap-nextstart-global-scan` 唯一 0 差、次近邻 `full-attr-global-scan` 差 303 元素、v218 自己的格退到 480 ⇒ 改动非死代码；
A 组 10/10 与 v218 逐字节、B 组 7/7 真分岔、C 组 10 条退化全 `rc=0`）。
它把环绕起点从 `ptr_x[b]` 后移到 `ptr_x[b+1]`（末批钳到 `px[bx]`），是"起点"这一维最后一个未打的取值。
预登记：`1.0` ⇒ 收工；非 `1.0` ⇒ **起点维度彻底关账**（`0 / px[b] / px[b+1] / py[b] / 钳末批 / px 反查` 六个取值全打过），
此后只剩"选区（前 K / 后 K）"与"坐标系（全局 / 局部）"两维可动。
"""
with io.open(P2, 'w', encoding='utf-8', newline='\n') as f:
    f.write(t2.rstrip('\n') + '\n' + sec2)
b2 = open(P2, 'rb').read()
assert b2.count(b'\r\n') == 0
assert not [c for c in b2.decode('utf-8') if ord(c) < 0x20 and c not in '\n\t']
print('FIRE_1118.md ->', len(b2), 'B')

# ---------- 3) 台账三件套 ----------
for cmd in (['python', 'tools/shots.py', 'add', SID, 'v224-wrapequal', 'Wrong Answer'],
            ['python', 'tools/shots.py', 'sync'],
            ['python', 'tools/shots.py', 'table', '--tsv', '--md'],
            ['python', 'tools/shots_verify.py']):
    r = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    print('$', ' '.join(cmd), '->', r.returncode)
    out = (r.stdout or '').strip()
    print(out[-600:] if out else '')
    if r.returncode != 0:
        print('STDERR', (r.stderr or '')[-800:])
        sys.exit(1)
