# -*- coding: utf-8 -*-
"""把 ASK_1 + ASK_2 合并成一份可整段贴出的稿子（PASTE_ONE.md）。

不手抄任何数字：直接读两页原文，切掉各自的一级标题，前后加合并说明。
断言：两页里被引用的关键表/数字必须原样出现在成品里；md5 记进页脚。
"""

import hashlib
import io
from pathlib import Path

ROOT = Path(r"D:\cann_gcc_2026_mfg")
A1 = ROOT / "build/asks/ASK_1_ptr_endpoints.md"
A2 = ROOT / "build/asks/ASK_2_semantic_replay.md"
DST = ROOT / "build/asks/PASTE_ONE.md"


def body(path, first_h2):
    text = path.read_bytes().decode("utf-8")
    assert "\r" not in text, path.name
    i = text.index("\n" + first_h2)
    out = text[i + 1:].rstrip() + "\n"
    # 合并稿里这两页退一级：内层 `## ` -> `### `
    out = "\n".join(("#" + ln) if ln.startswith("## ") else ln for ln in out.split("\n"))
    return out


b1 = body(A1, "## 要问的两件事")
b2 = body(A2, "## 一句话")
m1 = hashlib.md5(A1.read_bytes()).hexdigest()
m2 = hashlib.md5(A2.read_bytes()).hexdigest()

HEAD = """# 【radius 算子】两问，能一起回答最好

> 我们是 radius 这道题的参赛队。两问都不涉及隐藏输入内容；第 2 问只需要回传 **24 个 `int64`**。
> 本文件由 `build/asks/ASK_1_ptr_endpoints.md`（md5 `%s`）与
> `build/asks/ASK_2_semantic_replay.md`（md5 `%s`）合并生成，**数字与表格均为原文，未手改**。

---

## 问 1 —— 同一次用例执行内，`ptr` 端点是否等于张量维度（2 个布尔）

""" % (m1, m2)

MID = """
---

## 问 2 —— 用一份固定输入跑一次 golden，回传完整 `out`（24 个 `int64`）

"""

FOOT = """
---

## 我们要拿这两份答案做什么（一句话）

问 1 决定「`ptr` 末项 vs 张量 shape」这一整支假说要不要花提交次数去试；问 2 一次性裁决
**扫描窗口 / 扫描起点 / `row1` 坐标系 / 未命中槽填充值 / 槽跨步 / `row0` 是否恒为查询号** 六维。
我们已用提交次数试了 92 次都没能把这六维同时压住，所以这两问的价值高于我们剩下的全部提交额度。

**回传格式**：问 1 两个布尔（或 6 个整数）；问 2 一串 24 个 `int64`（若不等于 `(2,12)`，请一并给出实际形状）。
"""

txt = HEAD + b1 + MID + b2 + FOOT
ctrl = [c for c in txt if ord(c) < 0x20 and c not in "\n\t"]
assert not ctrl, "控制字符"

# 关键内容必须在场（防止切错位置）
for must in ("[[4,0],[3,0],[2,0],[1,0],[0,0],[5,0],[6,0],[7,0]]",
             "[[0,0],[6,0],[7,0]]",
             "`[0, 5, 7, 8]`", "`[0, 1, 2, 3]`",
             "`0,0,0,0, 1,1,1,1, 2,2,2,2`", "环绕", "全量", "闭窗", "后缀",
             "`[0, 5, 8]`", "越界批"):
    assert must in txt, must
assert "24 个" in txt

with io.open(str(DST), "w", encoding="utf-8", newline="\n") as f:
    f.write(txt)
print("PASTE_ONE.md:", len(txt.encode("utf-8")), "B  lines=", txt.count("\n") + 1)
print("ASK_1 md5:", m1)
print("ASK_2 md5:", m2)
