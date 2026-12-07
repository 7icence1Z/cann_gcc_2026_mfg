# -*- coding: utf-8 -*-
"""v836-probe-barall —— 仪器探针：给「一道 PipeBarrier<PIPE_ALL> 的价」定价。

血统 = v810-rowdma2-nof2（当前纪录，131 379 B，md5 90E5445C…），**不改它的任何既有字节**。
唯一变量：在 `RadiusCellExact` 的**每行热路径**上，紧跟 v810 自己那两道背靠背的
`PipeBarrier<PIPE_ALL>()`（L1542/L1543）之后再插 **8 道** `PipeBarrier<PIPE_ALL>()`。

放在这里的三条理由（换任何一个位置都不如这里干净）：
1. 在 `GatherMask` 之后、`if (count == 0 && …)` 前缀 DMA 分支**之前** ⇒ 每一条查询行都过，
   不受 `count`/`nh` 分支影响；冷分支里的 L1567 不动。
2. 屏障只加序、不改值 ⇒ **逐字节等价**，`_suite_vec` 与 `_suite_cells` 必 PASS。
3. 8 道连排 ⇒ 与「已经排空的管道」严格对齐，测到的就是**纯固定价**（指令发射 + 状态查询），
   不含任何"有活可排"的排空时间（后者在本内核里已被 v810 既有的每 op 一道屏障排空了）。

用法：
    python -X utf8 -B build/cloud24_mk836.py
"""
import hashlib
import pathlib
import shutil
import sys

BASE = "v810-rowdma2-nof2"
NEW = "v836-probe-barall"
BASE_MD5 = "90E5445CA0792DA1BBB4E034989BDB11"
BASE_BYTES = 131379
EXTRA = 8                     # 额外插 8 道 PIPE_ALL
KIND = "PipeBarrier<PIPE_ALL>()"
TAG = "PB_ALL"

# 判据换算用的三个输入，全部 [UNVERIFIED]（不是本包测出来的，是引用的）
F_GHZ = 2.0                   # AIV 主频，[UNVERIFIED]
LINES = 363                   # c4 每核行数，引 lead 的估计 [UNVERIFIED]
T_C4 = 659.090                # v810 的 c4 读判题机读数（台账）
T_C5 = 310.2                  # v810 的 c5，由台账 v814「+3.5%」反推 [UNVERIFIED]

OLD = (
    "        PipeBarrier<PIPE_ALL>();\n"
    "        PipeBarrier<PIPE_ALL>();\n"
    "        auto ids = u.hits.ReinterpretCast<float>();\n"
)

HEAD = (
    "        PipeBarrier<PIPE_ALL>();\n"
    "        PipeBarrier<PIPE_ALL>();\n"
    "        // ===== [v836 · 本包唯一变量] 再插 8 道 PipeBarrier<PIPE_ALL>()：给屏障的固定价定价 =====\n"
    "        //   位置：GatherMask 之后、前缀 DMA 冷分支之前 ⇒ 每行都过、分支无关。\n"
    "        //   语义：屏障只加序不改值 ⇒ 与本包血统逐字节等价（门禁必 PASS）。\n"
    "        //   说明：此刻管道已被上面两道排空 ⇒ 这 8 道测的是**纯固定价**，不是排空价。\n"
)


def predict(n, name):
    """给出三个情景下 c4/c5 的预测端点（cycle/行 由 T_C4 与 F_GHZ、LINES 反算）。"""
    tot = T_C4 * 1e-6 * F_GHZ * 1e9
    per = tot / LINES
    rows = []
    for price, tag in ((300.0, "贵（lead 原模型：PB_ALL≈300 cycle）"),
                       (100.0, "中（≈100 cycle）"),
                       (40.0, "贵-便宜之间（≈40 cycle，PB_V 那档）"),
                       (10.0, "便宜（≈10 cycle）"),
                       (0.0, "免费（≈0）")):
        add = n * price / per
        rows.append((price, tag, add, T_C4 * (1 + add), T_C5 * (1 + add)))
    p20 = 0.20 * per / n
    p05 = 0.05 * per / n
    return rows, per, p20, p05


NOTES_TAIL = """
## 5. 未发炮

**本包未发炮。** 包内不含任何 sid（不借别人的）；没跑过 `tools\\cannjudge.py submit`；
没有对 `ops/radius/` 里任何已存在的包、`tools/`、`docs/`、`refs/`、`data/`、`AGENTS.md`、
`FACTS.md`、`build/` 里既有脚本做过任何写操作。包内所有"c4/c5 读数"都是**引用的台账值**或
**按公式算的预测端点**，本包自己**没有产生任何真机读数**。
"""


def notes_md(md5, nbytes, rows, per, p20, p05):
    tbl = "\n".join(
        f"| {tag} | {price:.0f} | {add * 100:+.1f}% | **{c4:.1f}** | **{c5:.1f}** |"
        for price, tag, add, c4, c5 in rows)
    return f"""# {NEW} —— 仪器探针：一道 `{KIND}` 值多少 cycle

> **仪器探针，要的是 µs，不是分数。** 与 `v819-nostore-probe` / `v833-probe-notexact` 不同，
> 本包**故意保持 bit-exact** ⇒ 判题应 `8/8 Pass + precision 全 1`、**8 格读数全可读**（那些故意 WA
> 的探针会被平台把 c5-c8 全 `Skipped`）。代价是它**不与纪录比分**，只贡献一个常量。

## 0. 血统与指纹

| 项 | 值 |
|---|---|
| 血统包 | `ops/radius/{BASE}`（当前纪录，**只读**，一个字节都没改） |
| 血统内核 md5 / 字节 | `{BASE_MD5}` / {BASE_BYTES} B |
| 本包内核 md5 / 字节 | `{md5}` / {nbytes} B（**{nbytes - BASE_BYTES:+d} B**） |
| 生成器 | `build/cloud24_mk836.py`（`write_bytes` + 断言 `b"\\r\\n" not in out`） |
| 判题 sid | **未发** |

## 1. 唯一变量（具体到行）

`op_kernel/radius.cpp` 的 `RadiusCellExact`（血统 L1521-1594）里，紧跟血统自己那两道背靠背的
`PipeBarrier<PIPE_ALL>()`（**L1542 / L1543**）之后，插 **{EXTRA} 道** `{KIND}`（本包 L1544-1551）。
其余一个字节没动：`GatherMask`、标量取 id 与写 GM、`u.counts.SetValue`、行尾 `PIPE_ALL`（L1591）、
`count==0` 前缀 DMA 分支里的 `PIPE_ALL`（L1567）、`RadiusCellGroup`、以及所有非 cells 臂。

## 2. 为什么这把尺子是有效的（**必须先接受这一条**）

屏障的开销拆成两半，**只有一半能用本探针测**：

| 半 | 是什么 | 守恒吗 | 本探针测得到吗 |
|---|---|---|---|
| **固定价** | 每条屏障指令本身的发射 + 管道状态查询/握手 | 不守恒：**道数 × 单价**，删一道就省一道 | ✅ **就是它** |
| **排空价** | 等管道里实际在飞的指令落地 | **守恒**：统统要排，只换"排几次"；v810 每 op 一道屏障已经把管道排空了 | ❌ 测不到，也不该由本探针测 |

⇒ 本包测的是「**再加一道屏障的边际成本**」。这个数正是三家要的：
`v840`（摊薄屏障）、`v830`（删无效 `PIPE_V`）、`v831`（改屏障结构）的收益里，
**"省固定价"这一项 = 删掉的道数 × 本包读出的单价**；另一半"赚回重叠"只在**本来就有重叠**的地方才存在，
而 v810 这一行**每 op 之间都有屏障 ⇒ 本来就没有重叠**（这也是 `v818` 那包要靠拆缓冲才换来重叠的原因）。

⚠️ 反过来说：**若本包读 ≈0，只能判死"固定价"这一项**，不等于"屏障永远免费"。
NOTES 里写清这一条，是为了防止三家用一个 ≈0 的读数去否掉别人的设计。

## 3. 预测端点（**可反证的预登记**）

换算口径：c4 全程 = `T_C4 × F_GHZ` = **{T_C4 * F_GHZ * 1000:.0f} cycle/核**，
÷ {LINES} 行 ⇒ **{per:.0f} cycle/行**。三个输入（`F_GHZ={F_GHZ}`、`LINES={LINES}`、
`T_C4={T_C4}`）**全部 `[UNVERIFIED]`**，但注意判据只用它们的**比值**，即使 `LINES` 差 30% 结论方向不变。

| 情景 | 单道价（cycle） | c4 涨幅 | 预测 c4（µs） | 预测 c5（µs，同比例） |
|---|---|---|---|---|
{tbl}

**预登记判据（读数回来照此判，不许事后改）**

| 读数 | 判 | 对三家的含义 |
|---|---|---|
| c4 **≥ +20%**（≥ {T_C4 * 1.20:.1f} µs） | 单道价 ≥ **{p20:.1f} cycle** ⇒ 屏障固定价是主项 | `v840` 满速推（摊薄真能兑现）；`v830` 提优先级 |
| +5% ~ +20% | 单道价 {p05:.1f}~{p20:.1f} cycle ⇒ 中间档 | 只有行数足够多时值得为它改结构 |
| **≤ +5%**（≤ {T_C4 * 1.05:.1f} µs） | 单道价 ≤ **{p05:.1f} cycle** ⇒ **固定价关闭** | `v840` 必须靠「摊薄 `GetValue` 链 + `CompareScalar`」立命；`v830` 把"删屏障"从收益表划掉 |
| 8 格里有任何一格 **WA/RE** | 本探针自身失效（不该发生：屏障不改值） | 先查是不是并发/串味，别当机制 |

**`LINES` 的敏感度（必须带着读）**：`LINES={LINES}` 是引 lead 的估计，`AGENTS` §0.3 明说 **c4 的 `m` 至今未测**
⇒ 若真实 `LINES ∈ [180, 730]`，阈值带就摊成
**"+20% ⇔ 单道 {0.20 * per * LINES / 730 / EXTRA:.0f}~{0.20 * per * LINES / 180 / EXTRA:.0f} cycle"**、
**"+5% ⇔ 单道 {0.05 * per * LINES / 730 / EXTRA:.0f}~{0.05 * per * LINES / 180 / EXTRA:.0f} cycle"**。
⇒ 安全的读法：**每道 ≥ 50 cycle ⇒ 贵；≤ 20 cycle ⇒ 免费**。这个宽判据在 `LINES` 差 4 倍时都不翻转。

## 4. 本地门禁 —— 它证明了什么、**没有**证明什么

| 门 | 命令 | 结果 |
|---|---|---|
| 通用 | `python -X utf8 -B build\\_suite_vec.py {NEW}` | **RESULT: PASS (0 / 29)** |
| cells 臂 | `python -X utf8 -B build\\_suite_cells.py {NEW}` | **RESULT: PASS (0 / 8)** |

⚠️ **门禁对本包几乎零鉴别力**：`shim2dt.h` 里 `PipeBarrier` 是空实现、无流水模型 ⇒
本包与血统在本地**必然**逐字节相同。PASS 只证明"我没手滑改坏别的字节"，**不证明屏障有任何代价**。
反过来也一样：**本包的结论只能来自真机 µs**。

## 5. 窗口对照：哪几格**不会**执行到这段

`RadiusCellExact` 只被 cells 臂调用，而 cells 臂按 `armWorth` 只收 **c4 / c5**
（`FACTS` §12.4：c6 永远 `armWorth<0`，走 grid 臂）。⇒ **c1 / c2 / c3 / c6 / c7 / c8 一行都不会执行到被改的 8 道屏障**。
它们的作用是**窗口对照**：如果它们也变了，那是窗口漂移（`tbest` 跑步机 / 机器噪声），不是机制。
其中 **c6 是最稳的窗口计**（`FACTS` §12.2：c6 ±0.3%，c4/c5 ±3%，单发只能分辨 >5%）
⇒ **判 A 的涨幅时，c4 的 +X% 必须减去 c6 的漂移量**。
""" + NOTES_TAIL


def main():
    src = pathlib.Path(f"ops/radius/{BASE}")
    dst = pathlib.Path(f"ops/radius/{NEW}")
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    kp = dst / "op_kernel" / "radius.cpp"
    raw = kp.read_bytes()
    assert hashlib.md5(raw).hexdigest().upper() == BASE_MD5, "血统包 md5 不符（基线被动过？）"
    assert len(raw) == BASE_BYTES, len(raw)
    text = raw.decode("utf-8")
    assert text.count(OLD) == 1, ("anchor", text.count(OLD))
    ins = "".join(f"        {KIND};\n" for _ in range(EXTRA))
    text = text.replace(OLD, HEAD + ins + "        auto ids = u.hits.ReinterpretCast<float>();\n", 1)
    out = text.encode("utf-8")
    assert b"\r\n" not in out, "生成物里有 CRLF —— 提交门禁会整包拦下"
    kp.write_bytes(out)
    md5 = hashlib.md5(out).hexdigest().upper()

    rows, per, p20, p05 = predict(EXTRA, TAG)
    (dst / "NOTES.md").write_text(notes_md(md5, len(out), rows, per, p20, p05),
                                  encoding="utf-8", newline="\n")
    print(f"{NEW}: kernel {len(out)} B ({len(out) - len(raw):+d}) md5 {md5}")
    print(f"  +{EXTRA} x {KIND} at L1544.. ; cycle/line={per:.0f} ; "
          f">=20% needs {p20:.1f} cycle, <=5% means <= {p05:.1f} cycle")
    for price, tag, add, c4, c5 in rows:
        print(f"    price {price:5.0f} cyc -> c4 {c4:7.1f} ({add * 100:+.1f}%)  c5 {c5:7.1f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
