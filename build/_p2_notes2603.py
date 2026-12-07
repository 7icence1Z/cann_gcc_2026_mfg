# -*- coding: utf-8 -*-
import io

p = 'ops/radius/v2603-globalscan2p/NOTES.md'
t = io.open(p, encoding='utf-8', newline='').read()

old = "| `pre_submit.py ops\\radius\\v2603-globalscan2p --semantics contract` | 见 §9（发炮前跑） |"
new = "| `pre_submit.py ops\\radius\\v2603-globalscan2p --semantics contract` | **S1/S2/S3 OK；S6 FAIL、S4 FAIL（64/519）** —— 判读见下 |"
assert t.count(old) == 1, 'anchor1'
t = t.replace(old, new)

old2 = "> 门禁盲点（与 v2602 同一条）"
new2 = (
    "**S6 红是预期的，而且这条读数本身有用**：本仓语义矩阵（`tools/radius_ref.py` 的 golden 枚举）里每一格\n"
    "都假设「命中不足 K 时空槽写 `(-1,-1)`」，**没有任何一格编码「循环填满」** ⇒ 任何实现 §3 模型的 kernel\n"
    "都不可能和某一格全等。实测最接近的是 `wrap-pxbatch-global-scan`，**只错 8 个元素** —— 这 8 个正是新开始\n"
    "被填的槽（519 例里只有极少数查询 `h < K`）⇒ **与 §3 模型自洽，不是实现 bug**。\n"
    "⚠️ 所以本炮的语义依据只认 §3/§4（判题机读数 + 逐元素对拍），**不认 S6**：矩阵给 v324 判的是\n"
    "`wrap-attr-global-scan-beyondclamp`，而 v324 的 overall 就是 WA ⇒ 矩阵与判题机已经冲突。\n\n"
    "> 门禁盲点（与 v2602 同一条）"
)
assert t.count(old2) == 1, 'anchor2'
t = t.replace(old2, new2)
io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
b = io.open(p, 'rb').read()
print('bytes', len(b), 'CR', b.count(b'\r'))
