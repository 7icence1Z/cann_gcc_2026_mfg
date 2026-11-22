# -*- coding: utf-8 -*-
"""把「核数臂」这一发读数写进 NOTES + PORTAL_STATE §4.3（写端/入口两条线的封口）。"""
import io

NOTES = "ops/radius/v532-probe-wr511/NOTES.md"
DOC = """
### 4. 核数臂（bit3 = 8，host 把 `block_dim` 压到 4）：**32/32 格全慢**

| 臂 | 配对中位省 | 相对 d0 | 逐格方向 |
|---|---|---|---|
| bit3 核数 20/40 → 4 | **−3.31 µs** | −17.1% | **0 快 / 31 慢 / 1 噪声** |

⇒ **入口那 12 µs 不是"每核唤醒 / 每核读一次 tiling"的钱**：把核数压到 4（省 16~36 个核的唤醒与 tiling DMA）
反而慢 3.3 µs，因为每核摊到的查询从 1 条变成 5~19 条。
⇒ **本仓 `block_dim = min(m, num_cores_aiv)` 这个选择已经是好的**，核数是入口上的**反向**旋钮。
⇒ 到这一步，入口那一整块**没有任何属于我们的旋钮了**（核数否掉、编译实例数 `v385` 否掉、体积 `v378`/`v385` 否掉、
   `Init`/`Process` 里全是标量常数算术）⇒ 入口 = 框架 launch + aclnn 派发 + tiling 读，**只能记，不能改**。

### 5. 本仪器到此的完整位图

`bit0` 命中写 / `bit1` 空槽填充 / `bit2` 入口即返 / `bit3` 核数压 4。
全部位已用过，全部读数已进 `build/devlab/notes/PORTAL_STATE.md` §4.2–§4.3。
"""
t = io.open(NOTES, encoding="utf-8").read()
if u"### 4. 核数臂" not in t:
    io.open(NOTES, "a", encoding="utf-8", newline="\n").write(DOC)
    print("NOTES 4/5 appended")
else:
    print("NOTES already")

P = "build/devlab/notes/PORTAL_STATE.md"
SEC = """
### 4.3 核数臂（2026-11-22 09:0x）：**入口里没有属于我们的旋钮了**

`bit3` = host 把 `block_dim` 压到 4（内核本来就按 `q0 = m*bid/bn` 分查询，核数 < m 是正常路径，语义不变）。
读数（同一二进制、逐 rep 交替、32 格）：**配对中位 −3.31 µs（−17.1%），0 快 / 31 慢 / 1 噪声** ⇒ **压核数全慢**。

⇒ **入口那 12 µs 不是"每核唤醒 + 每核一次 tiling 读"**：省掉 16~36 个核反而慢 3.3 µs（每核查询数从 1 变 5~19）。
⇒ 本仓 `block_dim = min(m, num_cores_aiv)` **已是最优方向**，核数是入口上的**反向**旋钮。

**入口这一整块的封口（四条独立否决）**：核数（本条）｜编译实例数（`v385-onekey` −0.70）｜体积（`v378`/`v385` 0.005 µs/KB）
｜`Init`/`Process` 内容（全标量常数算术）⇒ **入口 = 框架 launch + aclnn 派发 + tiling 读，只能记不能改。**

**到此，全项目的杠杆清单只剩一条：“换一个更快的平台入口” —— 而我们拿不到它。**
计算路径（roofline 0.11 cyc/元素）｜写端（4.5%）｜入口（框架）三条线全部关闭。
"""
t = io.open(P, encoding="utf-8").read()
if u"### 4.3 核数臂" not in t:
    io.open(P, "a", encoding="utf-8", newline="\n").write(SEC)
    print("PORTAL 4.3 appended")
else:
    print("PORTAL 4.3 already")
