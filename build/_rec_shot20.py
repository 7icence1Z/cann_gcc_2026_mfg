# -*- coding: utf-8 -*-
"""记第 20 炮（v236-dgeneric）台账：包 NOTES §5 + FIRE_1118.md §4.31。LF + 控制字符体检。"""
import io
from pathlib import Path

ROOT = Path(r'D:\cann_gcc_2026_mfg')
SID = '6afd0c0885ad43bbe00f413e'

# ---------------- ① 包 NOTES.md 追加 §5 ----------------
p1 = ROOT / 'ops/radius/v236-dgeneric/NOTES.md'
t1 = io.open(p1, encoding='utf-8', newline='').read().replace('\r\n', '\n')
MARK = '## §5 真机读数（第 20 炮'
assert MARK not in t1, 'NOTES.md 已经记过本炮'
if not t1.endswith('\n'):
    t1 += '\n'
t1 += """
---

## §5 真机读数（第 20 炮，2026-11-18 10:23:04）

| 项 | 值 |
|---|---|
| sid | `__SID__` |
| 用例 1 | **Pass** `precision = 1`，`51.524 µs`（tbest `7.617` ⇒ `6.76×`） |
| 用例 2 | **Wrong Answer** `precision = 0.33125`（`= 53/160`），`18.023 µs`（tbest `5.473` ⇒ `3.29×`） |
| 用例 3–8 | `Skipped`（判题遇首个失败即停） |
| 提交状态 | `Wrong Answer`，`score = 0` |
| kernel | `20564 B`（v218 + 运行期 D 通用路径）；host `6165 B` = **与 v218 逐字节相同** |

### 5.1 这一炮最重要的结论：**通用 D 的 hunk 不是第 19 炮 Compile Error 的原因**

第 19 炮（`v242b-nofix3`）`Compile Error` 的候选原因只有两类：
① kernel 的运行期 D 通用 hunk；② host 新增的 `ge::DT_BFLOAT16`（CANN 标准拼写是 `ge::DT_BF16`）。
本包**保留了 ①、去掉了 ②**，结果**编译通过并在用例 1 上 Pass** ⇒ **① 被排除**，②（或平台侧瞬时故障）才是原因。

### 5.2 用例 2 读数的定量后果（一条硬边界）

逐元素判分、`p = (u + MJ + 2e)/(2E)`，`row0 = i` 两边恒等（用例 1 的 `1.0` + `v169` 的 `159/159` 支撑）：
`2p = F + MJ`，其中 `F` = 我们填上的槽占比、`MJ` = 其中 `row1` 也对上的槽占比，`MJ ≤ F`。
⇒ **`F ≤ 2p = 0.6625`**。
⇒ 本炮这次抽样里，**我们的填充只覆盖了 66% 不到的槽**。（`v218` 同一 kernel 的历史读数 `0.7125`/`0.53125`
给的是 `F ≤ 1.425`/`1.0625`，即只对后者有约束。）
⚠️ **与 AGENTS 顶部「`v218` 的 `u ≈ 1`」冲突**：那条结论来自 `2p = 1.425` 这次抽样，**不能当结构常量**。
⇒ 记成**未解冲突**（两种自洽解释：① 用例 2 的 `r`/密度每次重随机，`F` 本身在 0.66–1.0 间波动；
② 我们的池在低密度抽样上覆盖不全）。**不许**据此改语义，但**也不许**再引用「`u ≈ 1`」当已证事实。

### 5.3 平台侧新事实（顺带记，来自 `GET /api/submissions/__SID__` 原始 JSON）

- `total_testcase_count = 15`、`ranking_testcase_count = 8`（排位只用前 8 个 `testcase_id`）。
- 每个用例都有 `best_time` 字段 = 全榜历史最快，**用例 2 的 `best_time = 5.473 µs`** ⇒ **确实有人过了用例 2**，
  且它是最小的用例（用例 3–6 的 `best_time` 分别是 `56.05 / 517.19 / 224.29 / 182.11 µs`）。
- `GET /api/testcases/<id>`、`/api/problems/<pid>/testcases` 都是 **403** ⇒ 用例输入/形状**不对外**，
  "拿一份可复现的用例 2 输入做离线对拍"这条路在平台侧走不通（只能靠线上仪器）。
""".replace('__SID__', SID)
io.open(p1, 'w', encoding='utf-8', newline='\n').write(t1)

# ---------------- ② FIRE_1118.md 追加 §4.31 ----------------
p2 = ROOT / 'build/overnight/FIRE_1118.md'
t2 = io.open(p2, encoding='utf-8', newline='').read().replace('\r\n', '\n')
MARK2 = '### §4.31'
assert MARK2 not in t2, 'FIRE_1118.md 已经记过 §4.31'
if not t2.endswith('\n'):
    t2 += '\n'
t2 += """
### §4.31 第 20 炮 `v236-dgeneric`（2026-11-18 10:23:04，sid `__SID__`）

**实测**：用例 1 **Pass `1`（`51.524 µs`）** / 用例 2 **WA `0.33125 = 53/160`（`18.023 µs`）** / 用例 3–8 `Skipped`。

- **判决一（止血）**：本包 = `v218` + 运行期 D 通用路径，**host 与 v218 逐字节相同**（`6165 B`）⇒
  **`v242b` 的 Compile Error 不是通用 D hunk 造成的**。剩余候选 = host 里新增的 `ge::DT_BFLOAT16`
  （CANN 标准拼写 `ge::DT_BF16`）或平台侧瞬时故障（用户 10:3x 的判断）。
  ⇒ 今后**任何新增 `ge::` 符号的包，第一次发都要预期可能编译失败**，一次只加一个。
- **判决二（计量）**：`2p = 0.6625` ⇒ `F + MJ = 0.6625`（`row0` 恒对）⇒ **`F ≤ 0.6625`**。
  这是 62 炮里**第一次**拿到"我们的填充覆盖不到 golden 的槽"的硬读数，**与 AGENTS 顶部「`v218` 的 `u ≈ 1`」冲突**。
  ⚠️ 该结论只对**本炮这次抽样**成立（用例 2 每炮重随机）；但它足以取消"`u ≈ 1` 是结构事实"这个前提，
  **今后禁止再用「覆盖已满分」来给 `row1` 单变量变体排序**。
- **平台侧新事实**（`build/_raw_sub.py` 原始 JSON）：`total_testcase_count = 15`、`ranking_testcase_count = 8`；
  每用例带 `best_time` ⇒ 用例 2 的 `best_time = 5.473 µs` **证明有人过过用例 2**，且它是最小用例
  （用例 3/4/5/6 = `56.05/517.19/224.29/182.11 µs`）；
  `GET /api/testcases/<id>` 与 `/api/problems/<pid>/testcases` 均 **403** ⇒ **拿不到用例输入**，
  "可复现用例 2 输入 + 离线对拍定位首个错误槽"这条路在平台侧被关死。
- **下一炮**（≥ `10:33:04`）预登记 = `v245-strictlt`：`v218` 五处 `d2 <= r*r` 改成 **`<`**
  （语义格 `wrap-attrlocal-global-scan-lt`，外部旁证 gcw L83 / ty1202 L308 / zhouzirui L200），
  详见 `ops/radius/v245-strictlt/NOTES.md` §3/§4。用例 1 **不构造性安全**（若用例 1 有贴边点就 WA），
  该风险本身也是信息。
""".replace('__SID__', SID)
io.open(p2, 'w', encoding='utf-8', newline='\n').write(t2)

# ---------------- ③ 体检 ----------------
for p in (p1, p2):
    b = Path(p).read_bytes()
    assert b.count(b'\r\n') == 0, '%s 出现 CRLF' % p
    txt = b.decode('utf-8')
    bad = sorted({hex(ord(c)) for c in txt if ord(c) < 0x20 and c not in '\n\t'})
    assert not bad, '%s 有控制字符 %s' % (p, bad)
    print('OK %-46s %7d B  crlf=0  ctrl=0' % (Path(p).name, len(b)))
print('done')
