# -*- coding: utf-8 -*-
import io

P = "build/research/night/NIGHT_REPORT_1122.md"
t = io.open(P, encoding="utf-8").read()
o = u"> 余下所有能改分的钱都在 **devlab（需要人给 host IP/端口）** 后面：写端 UB→GM `DataCopyPad` 的干净 A/B、cube。"
n = (u"> 余下所有能改分的钱都在 **devlab** 后面：写端 UB→GM `DataCopyPad` 的干净 A/B、cube。\n"
     u"> ⚠️ 卡口**不是 IP/端口**：是 Web IDE 的 `sessionId` cookie 过期（7~8 h 寿命），**人粘一行即解冻**，\n"
     u"> 见 `NEXT_DAY §11` / [`build/devlab/notes/PORTAL_STATE.md`](../devlab/notes/PORTAL_STATE.md)。")
assert o in t, "anchor missing"
io.open(P, "w", encoding="utf-8", newline="\n").write(t.replace(o, n))
print("ok")
