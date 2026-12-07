"""Append the v744-celltail judge fire to build/shotlog.tsv (6-column house schema)."""
import pathlib

ROW = "\t".join([
    "2026-11-24 14:47:13",
    "v744-celltail",
    "6b0532f185ad43bbe0e8d3e7",
    "8.913 / 7.177 / 69.525 / 671.543 / 315.012 / 420.266 / 9.243 / 7.793",
    "**8/8 Pass，判据全负（空炮，回滚 v735）**：唯一变量 = cells 臂尾槽回填从"
    "「逐槽标量 GM 存」换成「UB 里 `Duplicate(-1)` 满 512 槽 + 分块 `DataCopy`」，净 +785 B。"
    "派生均分 ≈32.71（同窗 v735 ≈32.7–33.1）⇒ 空炮。**两个新事实**："
    "① 判题机 c4/c5 **没有未填满的尾槽**——若 §0.0 的「稀疏 20 命中×2 + 54 尾槽×2」成立，"
    "删掉尾槽回填应当大幅变快，实测 c4 反而 **636.308→671.543（+5.5%）**、c5 312.712→315.012（+0.7%）"
    "⇒ 判题 c4/c5 是**顶满 K** 的（c6 420.266 vs 425.430 只是噪声）；"
    "② 因此「56% 写回 = 尾槽回填」对判题口径**作废**，写回只剩「每命中 2 次标量存」这一半；"
    "而 +785 B 复现了既有的体积税（µs 格 −0.24 µs 级的窗口内涨落）。"
    "Codex 的 24 个变体全部建立在 ① 这个错误前提上。",
    "v735复测③(09:19, 32.33) / 尾槽回填对判题**零收益**",
])

p = pathlib.Path("build/shotlog.tsv")
text = p.read_text(encoding="utf-8")
if "6b0532f185ad43bbe0e8d3e7" in text:
    print("already logged")
else:
    if not text.endswith("\n"):
        text += "\n"
    p.write_text(text + ROW + "\n", encoding="utf-8", newline="")
    print("appended", len(ROW), "bytes")
lines = p.read_text(encoding="utf-8").split("\n")
print("rows:", len([x for x in lines if x.strip()]))
