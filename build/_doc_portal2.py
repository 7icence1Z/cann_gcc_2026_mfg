# -*- coding: utf-8 -*-
"""按监督员 05:5x 的②③两点改 PORTAL_STATE：不把"整晚不可用"写成结论，并写清"一次粘贴=7h 窗口"
与"粘贴后立刻 ping、立刻发写端 A/B"的动作顺序。"""
import io

P = "build/devlab/notes/PORTAL_STATE.md"
t = io.open(P, encoding="utf-8").read()

old = u"""## 2. 当前故障点：**cookie 过期**（精确到报文）

```
python -X utf8 -B build/_devlab.py ping          ⇒ ERROR: 'data'
原始报文（checkStatus，HTTP 200）                ⇒ {"code":401,"msg":"身份认证失败"}
```

`.secret/` 里三个同名文件的 mtime 就是它的寿命曲线：
`_session_old.txt` 11-20 19:26 → `webide_session.txt.bak` 11-21 12:28 → `webide_session.txt` **11-21 19:46**。
⇒ 这个 cookie 大约 **7–8 小时**就死一次，**每次都必须由人重新粘一行**（仓库里没有任何自动登录脚本，
`auth.txt` 不是这个站点的账号密码）。"""

new = u"""## 2. 当前故障点：**cookie 过期**（精确到报文）

```
python -X utf8 -B build/_devlab.py ping          ⇒ ERROR: 'data'
原始报文（checkStatus，HTTP 200）                ⇒ {"code":401,"msg":"身份认证失败"}
```

`.secret/` 里三个同名文件的 mtime 就是它的寿命曲线：
`_session_old.txt` 11-20 19:26 → `webide_session.txt.bak` 11-21 12:28 → `webide_session.txt` **11-21 19:46**。
⇒ 这个 cookie 大约 **7–8 小时**就死一次，**每次都必须由人重新粘一行**（仓库里没有任何自动登录脚本，
`auth.txt` 不是这个站点的账号密码）。

### 2.1 ⚠️ 口径更正：**不许写成「devlab 整晚不可用」**

`_session_and_query()` 在 `r.json()["data"]["ideRequestUrl"]` 成功之后才写 `.secret/ide_query.txt`
⇒ 那个文件的 mtime 就是**最后一次成功握手**的时刻。实测是 **11-21 22:20**（不是今早）。
逐条对齐时间线：

| 时刻 | 事实 |
|---|---|
| 11-21 19:46 | cookie 写入（粘贴时刻） |
| 11-21 **22:20** | **最后一次成功握手**（`ide_query.txt` mtime）⇒ 那时通道是**活的** |
| 11-21 22:20 + 7~8 h | cookie 理论寿命终点 ⇒ 约 **11-22 02:46 ~ 03:46** |
| 11-22 05:45 | 实测 `{"code":401}` ⇒ 已过期 |

⇒ 正确写法是：**「22:20 之后没有任何一次成功握手；cookie 理论活到约 03:00。
00:0x–02:4x 那几发是否尝试过 devlab、若尝试失败在哪一步，今晚无记录。」**
⇒ 反面写法（禁止）：「devlab 整晚不可用」—— 那会把一个**未验证的前提**写成交接事实，
让下一班以为"通道从来就坏"，从而不去查"是不是根本没人调"。

### 2.2 一次粘贴 = **一个约 7 小时的窗口**（把它当预算用，别当永久能力）

```
可用窗口 ≈ 粘贴时刻 + 7~8 h
```

⇒ 纪律：**粘贴后立刻 `ping`，通了就立刻跑写端 A/B**，不要把"一次粘贴"摊给一整天的活。
它是今晚四条结论（布局税 / 造表上限 +0.40 / 遍历段 roofline / 饱和快路 = 0）**共同指向的、
唯一能同时解锁「写端 UB→GM `DataCopyPad` 的 A/B」与「cube」的动作**。"""
assert old in t
t = t.replace(old, new)

old3 = u"""## 3. 解冻只要两步（人做，5 分钟）"""
new3 = u"""## 3. 解冻只要两步（人做，5 分钟；最省事的交班话术是「先粘一行 `sessionId=…`，再发写端 A/B」）"""
assert old3 in t
t = t.replace(old3, new3)
io.open(P, "w", encoding="utf-8", newline="\n").write(t)
print("PORTAL ok")

# NEXT_DAY §11 同步加同样的口径
P2 = "build/research/night/NEXT_DAY.md"
s = io.open(P2, encoding="utf-8").read()
o = u"""`.secret/webide_session.txt`（81 B = 一行 `sessionId=…`）是唯一的门，寿命 **7–8 小时**：
`_session_old.txt` 11-20 19:26 → `.bak` 11-21 12:28 → 当前 11-21 19:46（已死）。"""
n = u"""`.secret/webide_session.txt`（81 B = 一行 `sessionId=…`）是唯一的门，寿命 **7–8 小时**：
`_session_old.txt` 11-20 19:26 → `.bak` 11-21 12:28 → 当前 11-21 19:46（已死）。
⚠️ **不许写成「devlab 整晚不可用」**：`.secret/ide_query.txt` 的 mtime = 最后一次成功握手 = **11-21 22:20**
⇒ 那时通道是活的，cookie 理论活到约 **11-22 03:00**；00:0x–02:4x 是否尝试过、失败在哪一步**今晚无记录**。
⇒ 可用窗口公式 **≈ 粘贴时刻 + 7~8 h** ⇒ 粘贴后**立刻** `ping`、**立刻**发写端 A/B，别把一次粘贴摊给一整天。"""
assert o in s
io.open(P2, "w", encoding="utf-8", newline="\n").write(s.replace(o, n))
print("NEXT_DAY ok")
