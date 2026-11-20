"""AGENTS.md 2026-11-18 20:0x 更新：合并 v273 反证轮 + tp2-after-v273 复核轮，作废失效的"下一发候选"表。

两处替换，逐处 count==1 断言；只写 LF；写完自检控制字符 / sid 计数 / 关键锚点。
"""

import io
import re

PATH = "AGENTS.md"

OLD_TABLE = """> ## ▸ 下一发的候选（按推荐排序）
> | 候选 | 内容 | 判据 | 成本/风险 |
> |---|---|---|---|
> | **① 钉 `m`** | 只标记前 `q = 5` 个查询 | **`p = f·q/(2m)`**（`f` = 该窗口活率）⇒ 只有**先信 `v258` 的"`[0,m/4)` 零死槽"**时才能取 `f = 1` 得到 `m = q/(2p)` | ⚠️ 与 ⛔v263 **同一类退化**（活率 × 刻度两未知）；且 `f=1` 正被 §六 的互斥指控 |
> | **② 分离 H-A/H-B** | 标记 `[0.35m, 0.45m)` | H-A ⇒ `0.025`；H-B ⇒ `0.0125` | 1 发；**得先知道 `m`**，否则窗口量化不可控 |
> | **③ 确认右块全死** | 标记 `[0.40m, 0.50m)` | H-A、H-B 都预期 `0` | 1 发；`0` 与"包坏了"不可分辨，价值低 |
> | **D3 批属性** | 只标记 `b == 某值` 的查询 | 活槽位置是否吻合"某几个 y 批" | 1 发/批值 |
> | **D2 值扫描** | 把死区 `row0` 换成候选值 | 每发一个候选 | 1 发/候选，很贵 |
> | **`v262-bandredo`** | 块 0 额外把死区重写一遍 `(i,-2)` | `0.496875` ⇒ 确实漏写；`0.425` ⇒ "根本没写"被排除 | 1 发；`fillaudit` 已把"没写"排到 ≤1% ⇒ 期望 `0.425` |
> | **⛔ `v263-kmeter`（作废，别发）** | 只标记每查询首槽 `c == 0` | `p = f₁/(2K)`：**`K` 与首槽活率纠缠**，落在网格也不验收跨步 | 已造包、门禁 PASS、**按用户判决不发** |
> | **`v262-q2rep`（复现炮）** | 与 `v260` 四个上传文件**逐字节相同** | 读 `0.1625` ⇒ 同包波动已到 4 槽（我们用来分 H-A/H-B 的幅度就是噪声）；仍读 `0.175` ⇒ **只说明两次一致，给不出噪声上界、也不裁决死槽位置** | 1 发；**只在还打算用锚点读数做决策时才值得花** |"""

NEW_TABLE = """> ## ▸ 下一发的候选：**原表（钉 `m` / 分离 H-A/H-B / `v262-bandredo` / `v262-q2rep` / ⛔`v263` / D2 / D3）整表作废**
> —— 18:0x 已判"锚点尺不可裁决"，靠它的读数做决策的炮一律不发。**现行候选只看 🔵 18:5x 的两问（[`build/asks/`](build/asks/README.md)）与本文 🟣⑥ 的 `H_occupied` 探针。**"""

OLD_BLOCK_START = "# 🟣 2026-11-18 19:5x "
OLD_BLOCK_END = "\n# 🕐 2026-11-18 10:06 "

NEW_BLOCK = """# 🟣 19:5x 反证轮 + 20:3x **`tp2-after-v273` 复核轮（0 炮，仍 46/50）**：**瓶颈是槽位占用，不是 `row1`**（[`build/cex273/REPORT.md`](build/cex273/REPORT.md)、[`build/after273/REPORT.md`](build/after273/REPORT.md)）
>
> **①** `v273` 行归属穷举 **91,936 点、七项不变量全 0**（`v202` 同网格报 35,930 个共享行点 ⇒ 装置有分辨力）；真反例只在**并行度** `(m,k,bn)=(40,4,40)` 20/40 核（切点吸附绝对行首 + 两行共用 `bid`），真实 TP1 `(75,32)` 满核 ⇒ **当前零分影响**，修法则必须重跑装置。
> **②** 用户三反例**已实跑复现**：`reproduce_tp2_after_v273.py` exit 0、`PASS: 84 configurations`、`off→j=0/prec=1.0`、`fast→j=1/prec=0.5`；`layout`/`marker`/`pitched` 是**构造性反驳，不是 oracle**；FMA 只翻单点候选、**不移动占用** ⇒ 解释不了任何 `p < 0.5`。
> **③** 那条界要写成**双边**：`row1` 等 ⇒ 同占用 ⇒ `B ≤ A`；`A = E−D`、`2pE = A+B` ⇒ **`D ∈ [E−2pE, E−pE]`**。`v273` = **63.75–81.875%**、`v202` = 66.25–83.125%。**`p ≥ 0.5` 时恒空 ⇒ 88 行里 21 行不受约束**（`v247` 0.81875 / `v218` 0.7125 / `v115` 0.70 …）⇒ **"先查槽位"只对闭窗族成立；不许写成"`row1`-only 已被否掉"**（0.7125 只给 `D ≤ 0.2875E`，"占用全对 + `row1` 错 57.5%"依然自洽）。
> **④ 新事实（同占用对）**：`v218`（`row1=j`）0.7125 vs `v219-wraplocal`（`row1=j−xb`，其余逐字节同）0.325 —— 两者**占用完全相同**；若 `A = E` 则任何包 `p ≥ 0.5`，实测否则 ⇒ 该输入 **`D ≥ 0.35E`**、**wrap 天花板 `A/E ≈ 0.7`** ⇒ **wrap 族下一步不是 `row1`**。`row1` 坐标系已收口：**全局号**（`v219`/`v198` 的局部号都 ≤0.33）。
> **⑤** 内核在 `bx == 1, by > 1` 上与 [`radius_ref.py:618`](tools/radius_ref.py) 不一致（`one_x_two_y`：`[0,1,0,0]` vs `[0,-1,0,-1]`，因 `seg=(bx>1)` 关掉批逻辑；本地 519/519 `bx==by` ⇒ 门禁零覆盖）。**但可证不是病根**：`v169` vs `v202` 差 0.3375 > 同字节噪声上界 0.225，且两者差别整段藏在 `if (a.seg)` 里 ⇒ **`bx₂ ≥ 2`**。
> **⑥ 下一发（若发）= `H_occupied` 探针**：`row0` 照写（命中 `i`、空 `-1`）、**`row1` 全写 `-2`** ⇒ `p = A/(2E)` 精确等于占用一致率（**本机 7/7 逐槽校验相等**，[`build/after273/val_occupied.py`](build/after273/val_occupied.py)），天花板 `= 2p`。预登记：`p ≥ 0.45` ⇒ 占用基本对；**`p < 0.36` ⇒ 占用差 >28%，立即停止调 `row1`**。FP32 锁舍入降为"最后一发清扫"（文档自己也写不承诺过 TP2）。
> **⑦ 阻塞**：本机 `ASCEND_HOME_PATH` 空、无 `C:\\Ascend`、无 NPU ⇒ **文档优先级①（真 CANN 环境的输出描述符回放）本地做不了**，需另找一台有 CANN 的机器。"""


def main():
    with io.open(PATH, "r", encoding="utf-8", newline="") as f:
        text = f.read()
    before = len(text.encode("utf-8"))
    assert "\r\n" not in text, "source is not LF"

    assert text.count(OLD_TABLE) == 1, ("table", text.count(OLD_TABLE))
    text = text.replace(OLD_TABLE, NEW_TABLE)

    a = text.find(OLD_BLOCK_START)
    assert a >= 0, "block start not found"
    b = text.find(OLD_BLOCK_END, a)
    assert b > a, "block end not found"
    assert text.count(OLD_BLOCK_START) == 1, text.count(OLD_BLOCK_START)
    text = text[:a] + NEW_BLOCK + text[b:]

    ctrl = [c for c in text if ord(c) < 0x20 and c not in "\n\t"]
    assert not ctrl, ctrl
    assert text.count("  \n") == 0
    with io.open(PATH, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)

    after = len(text.encode("utf-8"))
    print("bytes %d -> %d (delta %+d)" % (before, after, after - before))
    print("headroom vs 65536:", 65536 - after)
    print("headroom vs 65141:", 65141 - after)
    print("sid24:", len(re.findall(r"\b[0-9a-f]{24}\b", text)))
    print("sec10:", "# 10. 上届 28 条纪律在哪" in text)
    print("purple:", "# 🟣 19:5x 反证轮" in text)
    print("no_old_table:", "钉 `m`** | 只标记前" not in text)
    print("tail_ok:", text.rstrip().endswith("每一条都对应一次真机失败或一整夜白干**"))


if __name__ == "__main__":
    main()
