import pathlib, hashlib
p = pathlib.Path(r"D:\cann_gcc_2026_mfg\build\ustax\REPORT.md")
s = p.read_text(encoding="utf-8")

old = "| **执行到，但不改行为** | c1/c7 `!a.seg`=true 本来就过 L2311；c8 `a.bx==1` 本来就过；`if (segA)` 那两处只有 c2（`bx>1`）能进 ⇒ **对三格是 no-op**（源码 L2335–2336 原文自证） |"
new = ("| **执行到，但三格行为不变** | `segA` 的消费点共 4 处：门 **L2340**、`if (segA)` **L2600**、`if (!segA)` **L2690 / L2697**。"
       "三格在**改前改后** `segA` 都求值为 **false**（`v2202` L2309：`a.seg && a.bx>1 && DD==2 && !FP16 && kk<64 && !gate322` —— "
       "c1/c7 是 `!a.seg`、c8 是 `bx==1`、c1/c7 还都是 `DD==3`）⇒ 唯一效果是把 `gate322`（`v2202` L2308 的运行时表达式）变成常量、被 DCE。"
       "**作者原文 v2474 L2335–2336 逐字**：「`segA` 只被 L2311 的门与 c2 档的 `RadiusRunSegVec` 选路消费 ⇒ 关掉不影响任何其它格（c8 是 `bx == 1`，本来就进不了 `segA`）」 |")
assert old in s, "row4 not found"
s = s.replace(old, new)

old2 = "| **0**（顺带把 `gate322` 变成死值被 DCE，最多再省几条标量） | **0** | **0 / 0** |"
new2 = "| **0**（`segA` 三格改前改后都 = false，唯一效果是 `gate322` 变常量被 DCE；即便算它省几条标量，也是 **≤ 个位数 cycle**，且 `gate322` 只被标量布尔用，不构成依赖层） | **0** | **0 / 0** |"
assert old2 in s
s = s.replace(old2, new2)
p.write_bytes(s.encode("utf-8"))
print("ok")
