# -*- coding: utf-8 -*-
"""把第 5/6 位次与分支表固化进 FIRE_1118.md（发射前写）。"""
import io


def wr(p, s):
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)
    b = open(p, 'rb').read()
    t = b.decode('utf-8')
    assert not [c for c in t if ord(c) < 0x20 and c not in '\n\t'], p
    assert b.count(b'\r\n') == 0, p
    print('%-42s %7dB %4d lines' % (p, len(b), t.count('\n')))


p = 'build/overnight/FIRE_1118.md'
t = open(p, encoding='utf-8', newline='').read()
assert t.count('\r\n') == 0

SEC = '''### 4.5 第 5 / 第 6 位次（2026-11-18 01:1x 定，发射前写）

#### 已就绪的两个候选（都不需要再动代码）

| 位次 | 包 | kernel md5 | 相对 `v115` 的唯一变量 | 用例 1 安全性 | S6 语义格 |
|---|---|---|---|---|---|
| 第 5 | [`v192-equalbatch`](../ops/radius/v192-equalbatch/NOTES.md) | `1FC00BF3`（13881 B） | 查询→批号：`ptr_y` 二分 → `i*By//M`（2 hunk） | **构造性**：`By==1 ⇒ b=0` | `suffix-equalbatch-globalj`（有现成格） |
| 第 6 | [`v169-fullscan`](../ops/radius/v169-fullscan/NOTES.md) 同族 | — | 窗 | 已实测 Pass | 全量窗 |

#### 一条先验判断（写下来以免夜里反复）

若第 4 炮（`v198`）读出 `0.50–0.75`，则 `H_local` 出局，**剩下唯一没被打过的维度就是"查询→批号"** ⇒ 第 5 位发 `v192`。
若第 5 炮也落在 `0.50–0.75`，则**题面三处歧义（窗 / 坐标系 / 落批）全部被实测否掉** ⇒ 只剩两类解释：
① 「golden 的候选池不是按 ptr 分段，而是别的规则」② 「`k`（每查询输出槽数）或 out 布局的理解错了」。
那时**不许再盲猜变体**，必须先做仪器炮把 `by₂` / `E₂` 量出来（`v215` 的编码法已经在用例 1 上验证可用）。

#### 关于 `H_pystart`（`v200`）的现行处置

仍**禁止发射**：`refs/radius-research` 已复现它会把上一个 x 批的点当邻居。若第 5 炮后仍无进展，
它的合法重做版本应是「后缀窗 + `xb = min(py[b], px[b])` 类钳位」而不是裸 `py[b]`，且必须重新过 S6。

#### 时间表（间隔硬门 ≥30 min）

`01:01:33` v195 → **`01:31:33` v198（已挂自动发射）** → `02:01:33+` v192（视读数） → `02:31:33+` 仪器/收尾。
夜内剩余额度充足（今日已用 3/50）；**但每炮必须先在门禁 PASS 且单变量可回答"唯一变量是哪一行"之后才允许发**。

'''
anchor = '## 5. 当前已排除清单（别重复打）'
assert t.count(anchor) == 1
t = t.replace(anchor, SEC + anchor, 1)
wr(p, t)
print('OK')
