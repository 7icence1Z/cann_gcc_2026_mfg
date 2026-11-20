# -*- coding: utf-8 -*-
"""记第 21 炮（v245-strictlt）台账：包 NOTES §6 + FIRE_1118.md §4.32。"""
import io
from pathlib import Path

ROOT = Path(r'D:\cann_gcc_2026_mfg')
SID = '6afd0e9e85ad43bbe0147d56'

body = """
## §6 真机读数（第 21 炮，2026-11-18 10:35:31 交，sid `__SID__`）

| 项 | 值 |
|---|---|
| 用例 1 | **Pass** `precision = 1`，`47.818 µs`（tbest `7.617` ⇒ `6.28×`） |
| 用例 2 | **Wrong Answer** `precision = 0.6125`（`= 98/160`），`16.033 µs`（tbest `5.473` ⇒ `2.93×`） |
| 用例 3–8 | `Skipped` |
| 门禁 | `RESULT: PASS 可以提交`；`S6 = wrap-attrlocal-global-scan-lt` 逐元素全等；`S4` 分歧 `68/519`（= 贴边格） |

### 6.1 三条判决

1. **用例 1 上 `<` 与 `<=` 逐位等价**（Pass，`1.0`）⇒ 用例 1 的数据里**没有任何 `d2` 恰等于 `r²` 的点**
   ⇒ 此前所有包的用例 1 Pass 都能被这一族比较符解释，**用例 1 对边界正交**（新事实，以后别再拿用例 1 判边界）。
2. **用例 2 上边界是活的**：本地 `S4` 报 `68/519` 条用例在 `<` 与 `<=` 下不同（fp16 量化导致贴边成批存在），
   线上这一炮读 `0.6125`，同一底座的 `<=` 版本历史读 `0.7125`/`0.53125`。
   ⚠️ 用例 2 每炮重随机 ⇒ 这三个数**不能直接排序**（纪律 2），只能说：**"贴边格确实影响用例 2"成立**。
3. **`0.6125` ⇒ `F + MJ = 1.225`**（`row0` 恒对）⇒ `F ∈ [0.6125, 1]`。
   与 `v236` 的 `F ≤ 0.6625` 并列 ⇒ **`F` 在 0.61–1.0 之间波动**，进一步支持"用例 2 的密度/`r` 每炮重随机"。

### 6.2 结论

边界方向**不是**唯一缺口（否则这一炮就该是 `1.0`）。`lt` 格**保留为活格**（用例 1 零风险、且它改变了用例 2 的读数），
但没有理由继续在这一维上打单变量。下一炮转"批号映射"维（`wrap-equalbatch-global-scan`，见 §4.32）。
""".replace('__SID__', SID)

p1 = ROOT / 'ops/radius/v245-strictlt/NOTES.md'
t1 = io.open(p1, encoding='utf-8', newline='').read().replace('\r\n', '\n')
assert '## §6 真机读数' in t1 and '待填' in t1
t1 = t1.replace("""## §6 真机读数（发炮后填）

> 待填：sid / 用例 1（Pass + µs）/ 用例 2（precision + µs）。""", body.strip() + '\n')
assert '待填' not in t1
io.open(p1, 'w', encoding='utf-8', newline='\n').write(t1)

fire = """
### §4.32 第 21 炮 `v245-strictlt`（2026-11-18 10:35:31，sid `__SID__`）

**实测**：用例 1 **Pass `1`（`47.818 µs`）** / 用例 2 **WA `0.6125 = 98/160`（`16.033 µs`）** / 用例 3–8 `Skipped`。
门禁 `PASS`、`S6 = wrap-attrlocal-global-scan-lt`（逐元素全等，`S4` 分歧 `68/519` = 贴边格）。

- **判决一（新事实）**：`<` 与 `<=` 在**用例 1 上逐位等价**（仍然 `1.0`）⇒ 用例 1 数据里**没有贴边点**
  ⇒ 用例 1 从此对"边界比较符"这一维**正交**，不许再拿它的 Pass 当边界证据。
- **判决二**：`<` 在**用例 2 上是活的**（本地 `68/519` 条用例两种比较符给出不同输出，源头是 fp16 量化后的成批贴边），
  线上读 `0.6125`。但同底座 `<=` 的历史读数是 `0.7125`/`0.53125`，**用例 2 每炮重随机 ⇒ 三者不可排序**（纪律 2）。
  ⇒ 结论只能是"边界影响了用例 2"，**不能**说"`<` 更好"。
- **判决三**：`0.6125 ⇒ F + MJ = 1.225 ⇒ F ∈ [0.6125, 1]`；与第 20 炮的 `F ≤ 0.6625` 并列 ⇒
  **`F` 在 0.61–1.0 波动**（第 20/21 炮把 AGENTS 顶部"`u ≈ 1` 是结构事实"这条彻底降级为"某几次抽样"）。
- **下一炮**（≥ `10:45:31`）预登记 = **`v246-equalbatch`**：`v218` 只把"查询→批号"从
  `searchsorted(ptr_y, i)` 改成 **`b = (i·By)//M`**（等分落批，语义格 `wrap-equalbatch-global-scan`）。
  **用例 1 构造性安全**（`by₁ = 1` 由 `v215` 实测 ⇒ `b ≡ 0` ⇒ 与 `v218` 逐位相同）。
  先验来源：AGENTS §0.2 那三行预测（`v169 0.5067 vs 实测 0.50625`、`v187 0.1467 vs 实测 0.15`）
  是 62 炮里唯一有"事前数值预测且两个独立读数都对上"的假设。
""".replace('__SID__', SID)

p2 = ROOT / 'build/overnight/FIRE_1118.md'
t2 = io.open(p2, encoding='utf-8', newline='').read().replace('\r\n', '\n')
assert '### §4.32' not in t2
if not t2.endswith('\n'):
    t2 += '\n'
t2 += fire
io.open(p2, 'w', encoding='utf-8', newline='\n').write(t2)

for p in (p1, p2):
    b = Path(p).read_bytes()
    assert b.count(b'\r\n') == 0, p
    txt = b.decode('utf-8')
    bad = sorted({hex(ord(c)) for c in txt if ord(c) < 0x20 and c not in '\n\t'})
    assert not bad, (p, bad)
    print('OK %-24s %7d B crlf=0 ctrl=0' % (Path(p).name, len(b)))
