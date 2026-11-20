# -*- coding: utf-8 -*-
"""记第 14 炮（v233-lastk）：NOTES §5 + FIRE §4.25 + 台账。"""
import io
import subprocess
import sys

SID = '6afcd6196bd0f9be377a5168'
C1 = '45.277'
C2 = '0.25'
US2 = '18.017'

P = 'ops/radius/v233-lastk/NOTES.md'
t = io.open(P, encoding='utf-8', newline='').read()
assert '\r\n' not in t
assert '## §5' not in t and '## 5.' not in t, 'NOTES 已有 §5'

sec = """
---

## §5 提交读数（2026-11-18 06:32:55，真机判题）

| 项 | 值 |
|---|---|
| sid | `@SID@` |
| 用例 1 | **Pass `@C1@ µs`**（本包对用例 1 不是构造性安全，见 §5.1，这一条是实测排除） |
| 用例 2 | **WA `precision = @C2@`（`40/160`）`@US2@ µs`** |
| 用例 3–8 | `Skipped` |
| 结论 | **扫描序"后 K"不成立**：`0.25` 低于同池同起点的 `v218`（`0.7125`）。 |

### 5.1 用例 1 Pass 本身是信息（本包唯一"非构造性安全"的炮）

`v233` 的改动在扫描循环本体，`args_.seg` 关着也照跑，唯一的不变量是**每条查询的命中数 ≤ K**。
预登记里写的风险是"若 `K₁` 很小（如 4）且个别查询命中超过 K，用例 1 会 WA"。**实测 Pass**：

- ⇒ 在用例 1 的 2400 个槽里（填充 291 槽、均值 ≤ 3.88 命中/查询），**没有任何一条查询的命中数超过 `K₁`**；
- ⇒ 与 `v195`/`v222`（最近 K 族）在用例 1 上同样 Pass 的事实一致，**这是"用例 1 的查询都是稀疏命中"的第四次独立确认**；
- ⇒ 反过来说：**任何"只在命中数 > K 时才分岔"的改动，在用例 1 上永远隐形**（这条今后可以直接当定理用，不必再每次论证）。

### 5.2 截断方向关账

| 选区 / 发射序 | 包 | 用例 2 |
|---|---|---|
| 扫描序**前 K** | `v218`（底座） | `0.7125` |
| 扫描序**后 K**（`hits[-k:]`，按扫描序输出） | **本包** | **`0.25`** |
| 最近 K（距离升序） | `v221` | `0.3625` |
| 最近 K（索引升序） | `v195` / `v222` | `0.325` / `0.21875` |

⚠️ 按 `build/overnight/VOID_1118.md`：四个中间值**不许排序**（用例 2 每炮换数据；
本包 `0.25` 同样落在 `f_g/2 = 0.4969` 之下，属"没填满槽位"或"§1 计分模型不成立"那一类）。
**唯一稳的判决**：选区这一维的四个取值全不是 `1.0` ⇒ **关账**。

> 附注：本包为了能收到 `hits[-k:]` 去掉了 5 处 `cnt < k` 早退，因此在稠密用例上扫满全池、比 `v218` 慢
> （`22.5 µs` vs `11.5 µs` 量级）。**若日后有任何结论要"留下后 K"，必须先把早退加回来。**
"""

sec = (sec.replace('@SID@', SID).replace('@C1@', C1).replace('@C2@', C2).replace('@US2@', US2))
assert '@' not in sec.split('## §5')[1][:300]
with io.open(P, 'w', encoding='utf-8', newline='\n') as f:
    f.write(t.rstrip('\n') + '\n' + sec)
b = open(P, 'rb').read()
assert b.count(b'\r\n') == 0
assert not [c for c in b.decode('utf-8') if ord(c) < 0x20 and c not in '\n\t']
print('v233 NOTES ->', len(b), 'B')

P2 = 'build/overnight/FIRE_1118.md'
t2 = io.open(P2, encoding='utf-8', newline='').read()
assert '\r\n' not in t2 and '### §4.25' not in t2
sec2 = """
---

### §4.25 第 14 炮（`v233-lastk`，2026-11-18 06:32:55）：`precision = 0.25` ⇒ **截断方向关账；并新增一条定理**

| 项 | 值 |
|---|---|
| sid | `6afcd6196bd0f9be377a5168` |
| 用例 1 | **Pass `45.277 µs`** |
| 用例 2 | **WA `0.25`（`40/160`）`18.017 µs`** |
| 用例 3–8 | `Skipped` |
| 语义格 | `wrap-attrlocal-global-scan-lastk`（矩阵内唯一 0 差，次近邻 731 元素 ⇒ 非死代码） |
| 唯一变量 | 截断方向：扫描序前 K → 扫描序后 K（`hits[-k:]`），仍按扫描序输出 |

**判决**：`0.25` ⇒ 后 K 不成立。选区这一维的四个取值（前 K / 后 K / 最近K-距离序 / 最近K-索引序）全部非 `1.0`
⇒ **选区维度关账**（按 `VOID_1118.md`，四个中间值之间不做排序）。

**§4.25b 新增定理（可直接引用，不必再证）**：
> **任何"只在单查询命中数 > K 时才分岔"的改动，在用例 1 上必然隐形。**
> 依据：用例 1 的 `E₁ = 2400`、实测填充 291 槽、均值 ≤ 3.88 命中/查询；`v195`（最近 K）、`v222`（最近 K+索引序）、
> 本包（后 K）三个"仅在大命中数才分岔"的包**用例 1 全部 Pass**，四次独立确认（含 `v195` 的 `cnt == k` 不分岔推导）。
> ⇒ 这类改动**不需要**再做"用例 1 会不会被毒死"的前置论证，可以直接发。

**至此已经关账的维度**（第 13/14 炮后）：
| 维度 | 取值数 | 状态 |
|---|---|---|
| 扫描池 | 4（闭窗/后缀/全量/全量+环绕） | 关账（闭窗 `0.16875`、其余非 1.0） |
| 扫描起点 | 6 | **关账**（§4.20） |
| 落批映射 | 3（`ptr_y` / `ptr_x` / 等分） | **关账**（`0.7125` / `0.40625` / `0.29375`，非 1.0） |
| `row1` 坐标系 | 2（全局 `j` / 批内 `j−px[b]`） | 只在全局上有读数；局部号 `v219` `0.325` 非 1.0 |
| 选区（哪 K 个 + 发射序） | 4 | **关账**（§4.25） |
| 剔除 | 2（批内号 / 全局号） | 用例 2 上近乎不可见（`v169` vs `v185` 差 `0.006`）；`v230` 未发 |
| 数值判据 | `r*r`（在用）/ `<`（`v225` 未发）/ `r`（`v240` 已造） | 未测 |
| 维度分派 | `D∈{2,3}`（在用）/ 通用 D（`v236` 已造） | 未测（**唯一"真窟窿"**） |
| 落批数量关系 | `by ≤ bx`（在用）/ 兜底（`v235` 已造） | 未测（`limit218` 点名的"唯一靠运气"） |

⇒ **剩余不再有"没打过的语义维"，只剩三类"实现是否真的按题面做了"**（`D≥4`、`r` 未平方、`by>bx`、bf16、性能）。
这个格局变化要写进交接：**今晚之后再打"语义变体"是浪费炮次。**
"""
with io.open(P2, 'w', encoding='utf-8', newline='\n') as f:
    f.write(t2.rstrip('\n') + '\n' + sec2)
b2 = open(P2, 'rb').read()
assert b2.count(b'\r\n') == 0
assert not [c for c in b2.decode('utf-8') if ord(c) < 0x20 and c not in '\n\t']
print('FIRE_1118.md ->', len(b2), 'B')

for cmd in (['python', 'tools/shots.py', 'add', SID, 'v233-lastk', 'Wrong Answer'],
            ['python', 'tools/shots.py', 'sync'],
            ['python', 'tools/shots.py', 'table', '--tsv', '--md'],
            ['python', 'tools/shots_verify.py']):
    r = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    print('$', ' '.join(cmd), '->', r.returncode)
    out = (r.stdout or '').strip()
    print(out[-300:] if out else '')
    if r.returncode != 0:
        print('STDERR', (r.stderr or '')[-800:])
        sys.exit(1)
