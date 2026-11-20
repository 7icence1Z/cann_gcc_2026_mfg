# -*- coding: utf-8 -*-
"""把用户的提交节奏新规写进 AGENTS.md 顶部（2026-11-18 10:06 起：间隔下限 10 min）。"""
import io

P = 'AGENTS.md'
t = io.open(P, encoding='utf-8', newline='').read()
assert '\r\n' not in t
mark = '> # 🟡 2026-11-18 01:1x 两条**解析**结论（发射前写，非事后凑数）'
assert t.count(mark) == 1

new = """> # 🕐 2026-11-18 10:06 **提交节奏新规（用户指令，取代过夜规则）**
>
> **相邻两次提交的间隔下限从 30 min 改为 10 min。** 过夜窗口（00:00–09:00）的 ≥30 min 要求已结束生效期。
> - 当日总额度仍是 **50 次/天**：11-18 已用 **18 次**（00:00–08:59），剩余约 32 次；
> - `reason=cooldown` 的 429 **也计入**当日次数（纪律 8），所以别贴着 10 min 顶，留 10–30 s 余量；
> - 台账三要素（sid + 用例 1 Pass+µs + 用例 2 precision+µs ⇒ 包 `NOTES.md` §5 / `build/shotlog.tsv` / `FIRE_1118.md` §4 / `shots_verify.py`）**不变**；
> - 门禁口径：**S6 必须是"与某一格逐元素全等"**。若某处修复在语义矩阵里**没有对应的格**（例如 `by > bx` 退回全量环绕），
>   门禁会必然 FAIL —— 这种包**不许糊弄过去**：要么退掉那处修复再发（`v242b-nofix3` 就是这么做的），
>   要么先在 `tools/radius_ref.py` 里补上那一格（但该文件已冻结，补格要单独评估）。

"""
t = t.replace(mark, new + mark)
with io.open(P, 'w', encoding='utf-8', newline='\n') as f:
    f.write(t)
b = open(P, 'rb').read()
assert b.count(b'\r\n') == 0
print(P, '->', len(b), 'B')
