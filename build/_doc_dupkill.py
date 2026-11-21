# -*- coding: utf-8 -*-
"""删掉 NIGHT_REPORT §1 里被我的重写切剩的旧表残块（第 42-53 行），并补 06:34 空过记账。
起因：上次重写用 t.index("---", start) 定位段尾，正好命中 markdown 表分隔行 |---|---| 里的 "---"，
于是把旧表从分隔行中间切断，后面 9 行旧数据 + 旧额度行留在原位 —— 与新表直接冲突（24.867 历史最高分等）。"""
import io

P = "build/research/night/NIGHT_REPORT_1122.md"
lines = io.open(P, encoding="utf-8").read().split("\n")
# 定位残块起点：以 " ---|---" 结尾的分隔行
i0 = None
for i, L in enumerate(lines):
    if L.strip().endswith("---|---|") and L.strip().startswith("---"):
        i0 = i
        break
assert i0 is not None, "sep not found"
# 残块终点：紧接着的第二条额度行
i1 = None
for j in range(i0, len(lines)):
    if lines[j].startswith(u"额度：11-22 已用"):
        i1 = j
        break
assert i1 is not None, "old quota line not found"
print("removing lines %d-%d" % (i0 + 1, i1 + 1))
print("\n".join(lines[i0:i1 + 1])[:400])
del lines[i0:i1 + 1]

# 在唯一剩下的额度行后补 06:34 空过记账
out = []
for L in lines:
    out.append(L)
    if L.startswith(u"额度：11-22 已用 **9 发**"):
        out.append(u"")
        out.append(u"**06:34 窗口故意空过（记账）**：`05:33:33 + 60 min = 06:33:33` 起已可发，但**没有一发值得发** ——")
        out.append(u"计算路径四条线全封（roofline 0.11 vs 0.156 cycle/元素、块壳 ≤+0.40、饱和快路 = 0、造表向量化上限 +0.40），")
        out.append(u"余下两个杠杆（写端 UB→GM `DataCopyPad` A/B、cube）**都卡在 devlab**。`v526-surowner` 已取消（第三次同点新增只会再测一遍 ~7.5% 的税）。")
        out.append(u"⇒ 41 发余额**不是省着不用，是没有正期望的目标**。")
io.open(P, "w", encoding="utf-8", newline="\n").write("\n".join(out))
print("ok")
