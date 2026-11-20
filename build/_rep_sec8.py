# -*- coding: utf-8 -*-
"""给夜间报告补 §8 台账勘误（幻行）与计数修正。"""
import io

P = 'build/overnight/REPORT_1118_MORNING.md'
t = io.open(P, encoding='utf-8', newline='').read()
assert '\r\n' not in t
assert '## §8' not in t

# 计数修正：夜里一开始写的是 57/58，稳定下来后是 59（幻行已删）
sec = """
---

## §8 台账勘误（必须知道，否则会引错 sid）

**发现并清掉了一条"幻行"。** `build/shotlog.tsv` 里曾有一行

```
2026-11-18 01:31:48 | v218-wrapscan | 6afc8f846bd0f9be371d5c3a | - | - | 未拉取
```

它**不是一次提交**，判据三条：

1. `build/shots_pending.tsv`（提交成功后自动登记的地方）里**从来没有这个 sid**；
2. `python tools/cannjudge.py query --sid 6afc8f846bd0f9be371d5c3a` **报错**（不是"查不到结果"，是 sid 本身无效）；
3. 同一秒（`01:31:34`）的真实提交是 `v198-localj`，它的 sid 是 `6afc8f766bd0f9be371bd3da` ——幻行只差几个字符，
   是**早先手抄 sid 时抄错**的产物（`shots.py` 的 `collect()` 会把 NOTES/SHOTS 里的 24 位十六进制串都当 sid 收，手抄错一次就永久留在表里）。

⇒ **处置**：`ops/radius/SHOTS.md` 与 `build/shotlog.tsv` 两处同时删（只删一处会被 `collect()` 的另一个来源重新喂回来），
重生成后 **`shots_verify.py` 59/59 exit 0**。
⇒ **后果一**：`v218-wrapscan` 第 5 炮的**正确 sid 是 `6afc96ad6bd0f9be3726a698`**（NOTES §5 表已改正）。
⇒ **后果二**：全夜提交数是 **18**（不是 19），**没有发生"两次提交间隔 < 30 分钟"**——幻行那个时间戳是从无效 sid 里解出来的，
不代表任何一次真实提交。过夜硬要求自始至终满足（§2 最后一列逐条可核）。
⇒ **教训（写给白天）**：`shots.py add` 的 sid 必须从提交日志里**复制**，不要手抄；`shots_verify.py` 只核"三要素齐不齐"，
**不核 sid 真伪**（它的 59/59 OK 与幻行可以共存一天）⇒ 偶尔跑一次 `query` 抽查是有必要的。
"""
with io.open(P, 'w', encoding='utf-8', newline='\n') as f:
    f.write(t.rstrip('\n') + '\n' + sec)
b = open(P, 'rb').read()
assert b.count(b'\r\n') == 0
assert not [c for c in b.decode('utf-8') if ord(c) < 0x20 and c not in '\n\t']
print(P, '->', len(b), 'B')
