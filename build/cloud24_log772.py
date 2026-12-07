# -*- coding: utf-8 -*-
"""Append the v772-qrowhoist judge fire to build/shotlog.tsv and refresh shots_pending."""
import pathlib

ROW = "\t".join([
    "2026-11-24 15:23:49",
    "v772-qrowhoist",
    "6b053b8685ad43bbe0008fb4",
    "9.083 / 7.170 / 70.846 / 660.189 / 313.052 / 400.916 / 9.533 / 7.933",
    "**8/8 Pass，precision 全 1，衍生 32.32（−0.42，判据半负）**：唯一变量 = 把三条写点热循环里"
    "**每命中重算的 int64 行基址**（`(qbase+q)*kk` ×2 处、`i*a.k` ×1 处）与 `a.ignSame` 运行时常量判据"
    "外提成循环不变量 + 两支特化循环，净 **+1507 B**。逐格："
    "**c6 425.4→400.916（−5.8%，本格历史最好；上一个是 v648 的 413.5）** ✔ 兑现；"
    "c5 312.712→313.052（**逐字节不动**）、c4 636.3→660.2（在 c4 的跨发噪声 ±5% 内，v735 四发是 632.7/636.3/757.9）；"
    "µs 四格 c1 9.151→9.083、c2 7.173→7.170、c8 7.940→7.933（全在噪声内）、c7 9.430→9.533、c3 70.095→70.846（略慢）。"
    "**两条新事实**：① **µs 格不付字节体积税** —— +1507 B 后 c1/c2/c8 一个都没变慢（c1 还快 0.7%）"
    "⇒ §0.5.5 的「加代码就是税」真正来源是 **UB 布局整体移位**，不是源码字节数（本包零新增 UB 槽 ⇒ 零税）。"
    "这条解锁了后续「可以加代码」的候选，不必再只做纯删。"
    "② **grid 臂是每命中指令受限、cells 臂不是** —— 同样的指令删除让 c6 −5.8%，"
    "而 c5 读数逐字节不动、c4 不动 ⇒ cells 臂的 128 次标量 GM 存是**发射/吞吐墙**，"
    "再删指令没用，只能减少存的次数；而减少存的次数需要「每查询行缓冲常驻」，"
    "在 cells 臂的「点砖外/查询内」结构下需要 nq×k 槽（nq≤8 才能放，但 nq=8 会让点砖重扫 65×）"
    "⇒ **cells 臂写端在本结构下不可批**（这是结构结论，不是没试）。",
    "v735复测③/④(32.3) / c6 首次破 420",
])

p = pathlib.Path("build/shotlog.tsv")
text = p.read_text(encoding="utf-8")
if "6b053b8685ad43bbe0008fb4" in text:
    print("already logged")
else:
    if not text.endswith("\n"):
        text += "\n"
    p.write_text(text + ROW + "\n", encoding="utf-8", newline="")
    print("appended", len(ROW), "bytes")
print("rows:", len([x for x in p.read_text(encoding="utf-8").split("\n") if x.strip()]))
