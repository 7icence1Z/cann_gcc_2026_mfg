# -*- coding: utf-8 -*-
"""把「devlab 卡在 host/port=None」这条错误记录换成实测诊断（cookie 过期）。"""
import io

P = "handoff/ours/QUEUE.md"
s = io.open(P, encoding="utf-8").read()
old = u"""- **卡口**：剩下的钱全在写端（UB→GM `DataCopyPad` A/B）与 cube，两者都要 devlab；
  `.secret/devlab.json` 的 `host/port` 仍是 `None`（本地无 910B）⇒ **需要人给 IP/端口**。"""
new = u"""- **卡口（05:45 已查清，之前的说法是错的）**：剩下的钱全在写端（UB→GM `DataCopyPad` A/B）与 cube，两者都要 devlab。
  ~~`.secret/devlab.json` 的 `host/port` 是 `None`~~ —— **那个文件不存在，这个说法作废**。
  真因是 **Web IDE 的 `sessionId` cookie 过期**：`build/_devlab.py ping` ⇒ `ERROR: 'data'`，
  原始报文 `{"code":401,"msg":"身份认证失败"}`。该 cookie 寿命约 **7–8 小时**，每次都要人重新粘一行。
  **解冻 = 人做两步**：① 把 Web IDE 控制台的 `sessionId=…` 整行覆盖 `.secret/webide_session.txt`；
  ② `python -X utf8 -B build/_devlab.py ping` 回 JSON 即通（若报 ECONNREFUSED 则在 IDE 终端跑
  `bash /workspace/dsh/bin/start_agent.sh`）。全文 [`build/devlab/notes/PORTAL_STATE.md`](../../build/devlab/notes/PORTAL_STATE.md)。"""
assert old in s
io.open(P, "w", encoding="utf-8", newline="\n").write(s.replace(old, new))
print("QUEUE ok")

P2 = "build/research/night/NEXT_DAY.md"
t = io.open(P2, encoding="utf-8").read()
ADD = u"""
## 11. devlab 通道的确切状态（2026-11-22 05:45 实读，取代一切旧说法）

**结论：卡在人给一次 cookie，不是 IP、不是端口、不是账号。**

| 旧说法 | 实测 |
|---|---|
| 「`.secret/devlab.json` 的 `host/port = None`」 | **该文件不存在，说法作废** |
| 「401 ⇒ cookie 过期，跳过」 | 对，但要写清是**哪一层**：`checkStatus` 就 401，`data` 都拿不到 |

```
python -X utf8 -B build/_devlab.py ping   ⇒  ERROR: 'data'
POST hidevlab.../checkStatus/2123632912856330240  ⇒  HTTP 200  {"code":401,"msg":"身份认证失败"}
```

`.secret/webide_session.txt`（81 B = 一行 `sessionId=…`）是唯一的门，寿命 **7–8 小时**：
`_session_old.txt` 11-20 19:26 → `.bak` 11-21 12:28 → 当前 11-21 19:46（已死）。
`.secret/agent_info.json` 的 `{"port": 9502, "token": …}` 没坏，通不了只是因为它在上游。

**人做两步即解冻**：① 覆盖 `.secret/webide_session.txt` 为新的 `sessionId=…`；
② `ping` 回 JSON ⇒ 通；若 `ECONNREFUSED` ⇒ IDE 终端跑 `bash /workspace/dsh/bin/start_agent.sh`。
步骤与第一发（写端 A/B）见 [`build/devlab/notes/PORTAL_STATE.md`](../../build/devlab/notes/PORTAL_STATE.md) §3–§4。
"""
io.open(P2, "w", encoding="utf-8", newline="\n").write(t.rstrip() + "\n" + ADD)
print("NEXT_DAY ok")
