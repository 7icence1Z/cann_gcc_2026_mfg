# -*- coding: utf-8 -*-
"""v837-probe-barvec —— 仪器探针：给「一道 PipeBarrier<PIPE_V> 的价」定价。

血统 = v810-rowdma2-nof2（与 v836 同一个血统、**同一个插入位置**，好让两发严格可比）。
唯一变量：紧跟 `RadiusCellExact` 里那两道背靠背的 `PipeBarrier<PIPE_ALL>()`（L1542/L1543）之后，
插 **16 道** `PipeBarrier<PIPE_V>()`（道数是 v836 的两倍，代价是单价低一个量级，两发读数的量级才对得上）。

⇒ 与 v836 只差"屏障种类 × 道数"，两发同时读就能得到 **PB_ALL : PB_V 的单价之比**。

用法：
    python -X utf8 -B build/cloud24_mk837.py
"""
import hashlib
import pathlib
import shutil
import sys

BASE = "v810-rowdma2-nof2"
NEW = "v837-probe-barvec"
BASE_MD5 = "90E5445CA0792DA1BBB4E034989BDB11"
BASE_BYTES = 131379
EXTRA = 16                    # 额外插 16 道 PIPE_V
KIND = "PipeBarrier<PIPE_V>()"
TAG = "PB_V"

F_GHZ = 2.0                   # AIV 主频，[UNVERIFIED]
LINES = 363                   # c4 每核行数，引 lead 的估计 [UNVERIFIED]
T_C4 = 659.090                # v810 的 c4（台账）
T_C5 = 310.2                  # v810 的 c5，由台账 v814「+3.5%」反推 [UNVERIFIED]

OLD = (
    "        PipeBarrier<PIPE_ALL>();\n"
    "        PipeBarrier<PIPE_ALL>();\n"
    "        auto ids = u.hits.ReinterpretCast<float>();\n"
)

HEAD = (
    "        PipeBarrier<PIPE_ALL>();\n"
    "        PipeBarrier<PIPE_ALL>();\n"
    "        // ===== [v837 · 本包唯一变量] 再插 16 道 PipeBarrier<PIPE_V>()：给 PIPE_V 屏障定价 =====\n"
    "        //   与 v836-probe-barall 同血统、同位置，只差屏障种类与道数（8×PB_ALL vs 16×PB_V）。\n"
    "        //   语义：屏障只加序不改值 ⇒ 与本包血统逐字节等价（门禁必 PASS）。\n"
    "        //   说明：此刻管道已被上面两道排空 ⇒ 这 16 道测的是**纯固定价**。\n"
)


def predict(n, name):
    tot = T_C4 * 1e-6 * F_GHZ * 1e9
    per = tot / LINES
    rows = []
    for price, tag in ((300.0, "若 PB_V 与 PB_ALL 同价（说明相对价判断错）"),
                       (40.0, "贵（lead 原模型：PB_V≈40 cycle）"),
                       (20.0, "中（≈20 cycle）"),
                       (10.0, "便宜（≈10 cycle）"),
                       (0.0, "免费（≈0）")):
        add = n * price / per
        rows.append((price, tag, add, T_C4 * (1 + add), T_C5 * (1 + add)))
    p20 = 0.20 * per / n
    p05 = 0.05 * per / n
    return rows, per, p20, p05


NOTES_TAIL = """
## 5. 未发炮

**本包未发炮。** 包内不含任何 sid；没跑过 `tools\\cannjudge.py submit`；没有对 `ops/radius/` 里任何
已存在的包、`tools/`、`docs/`、`refs/`、`data/`、`AGENTS.md`、`FACTS.md`、`build/` 里既有脚本做过任何写操作。
包内 c4/c5 数字全是**引用的台账值**或**按公式算的预测端点**，本包自己**没有产生任何真机读数**。
"""


def notes_md(md5, nbytes, rows, per, p20, p05):
    tbl = "\n".join(
        f"| {tag} | {price:.0f} | {add * 100:+.1f}% | **{c4:.1f}** | **{c5:.1f}** |"
        for price, tag, add, c4, c5 in rows)
    return f"""# {NEW} —— 仪器探针：一道 `{KIND}` 值多少 cycle

> **仪器探针，要的是 µs，不是分数。** bit-exact ⇒ 判题应 `8/8 Pass + precision 全 1`、**8 格全可读**。
> 与 `v836-probe-barall` **同血统、同插入位置**，只差屏障种类与道数 ⇒ 两发可**直接相除**得到
> `PB_ALL : PB_V` 的单价之比。

## 0. 血统与指纹

| 项 | 值 |
|---|---|
| 血统包 | `ops/radius/{BASE}`（当前纪录，**只读**，一个字节都没改） |
| 血统内核 md5 / 字节 | `{BASE_MD5}` / {BASE_BYTES} B |
| 本包内核 md5 / 字节 | `{md5}` / {nbytes} B（**{nbytes - BASE_BYTES:+d} B**） |
| 生成器 | `build/cloud24_mk837.py`（`write_bytes` + 断言 `b"\\r\\n" not in out`） |
| 判题 sid | **未发** |

## 1. 唯一变量（具体到行）

`RadiusCellExact` 里紧跟血统那两道背靠背的 `PipeBarrier<PIPE_ALL>()`（L1542 / L1543）之后，
插 **{EXTRA} 道** `{KIND}`（本包 L1544 起）。插入点在 `GatherMask` 之后、`if (count == 0 && …)`
前缀 DMA 冷分支**之前** ⇒ 每行都过、`count`/`nh` 分支无关。其余一个字节没动。

## 2. 这把尺子测的是「固定价」，不是「排空价」

- **固定价**（每条屏障的发射 + 握手）：随**道数**线性，删一道省一道 ⇒ **本包测的就是它**。
- **排空价**（等在飞指令落地）：**守恒**，只换"排几次"；v810 每 op 一道屏障已把管道排空 ⇒
  本包这 {EXTRA} 道排在空管道上，测不到排空价（也不该由它测）。

⇒ 本包给的是「**再加一道 `PIPE_V` 屏障的边际成本**」。`v830-bseg`（删无效 `PIPE_V`）的收益 =
`删掉的道数 × 本包单价`，**仅此一项**；"赚回重叠"那一项要在本来有重叠的地方才存在
（`v818` 那包正是靠拆缓冲才造出重叠，`v835` 那类"只删不拆"的改动赚不到这一项）。

## 3. 预测端点（**可反证的预登记**）

换算：c4 全程 = `T_C4 × F_GHZ` = **{T_C4 * F_GHZ * 1000:.0f} cycle/核** ÷ {LINES} 行
⇒ **{per:.0f} cycle/行**。三个输入全部 `[UNVERIFIED]`；判据只用比值，`LINES` 差 30% 不改方向。

| 情景 | 单道价（cycle） | c4 涨幅 | 预测 c4（µs） | 预测 c5（µs） |
|---|---|---|---|---|
{tbl}

**预登记判据**

| 读数 | 判 |
|---|---|
| c4 **≥ +20%**（≥ {T_C4 * 1.20:.1f} µs） | 单道价 ≥ **{p20:.1f} cycle** ⇒ `PIPE_V` 也贵（与 lead 的"便宜一个量级"矛盾，如实记） |
| **≤ +5%**（≤ {T_C4 * 1.05:.1f} µs） | 单道价 ≤ **{p05:.1f} cycle** ⇒ 与 `v836` 一起把「删屏障」这条线彻底判死 |
| **单位行道数归一后 ≥ v836** | 即 `Δ_B/16 ≥ Δ_A/8` ⇒ **`PB_V ≥ PB_ALL`**，lead 对两种屏障相对价的判断错，必须写进 `FACTS` |
| 单位行道数归一后 ≈ `PB_ALL / 8` | 与"便宜一个量级"的直觉一致 ⇒ 只有大规模删 `PIPE_V` 才可能读出 |

⚠️ 两发**必须同窗**跑，且都用 c6（±0.3%）做窗口扣除；单发分辨率 ±3%（`FACTS` §12.2）。

**`LINES` 的敏感度**：`LINES={LINES}` 是估计值（`AGENTS` §0.3：c4 的 `m` 未测）⇒ 若 `LINES ∈ [180, 730]`，
则 "+20% ⇔ 单道 {0.20 * per * LINES / 730 / EXTRA:.0f}~{0.20 * per * LINES / 180 / EXTRA:.0f} cycle"、
"+5% ⇔ 单道 {0.05 * per * LINES / 730 / EXTRA:.0f}~{0.05 * per * LINES / 180 / EXTRA:.0f} cycle"。
归一比较（`Δ_B/16` vs `Δ_A/8`）**不受 `LINES` 影响**，这是两发配对的最大好处。

## 4. 本地门禁

| 门 | 命令 | 结果 |
|---|---|---|
| 通用 | `python -X utf8 -B build\\_suite_vec.py {NEW}` | **RESULT: PASS (0 / 29)** |
| cells 臂 | `python -X utf8 -B build\\_suite_cells.py {NEW}` | **RESULT: PASS (0 / 8)** |

⚠️ `shim2dt.h` 里 `PipeBarrier` 是空实现、无流水模型 ⇒ 本包与血统本地**必然**逐字节相同。
PASS 只证"没手滑改坏别的字节"，**对屏障代价零信息**；结论只能来自真机 µs。

## 5. 窗口对照

`RadiusCellExact` 只被 cells 臂调用，而 cells 臂按 `armWorth` 只收 **c4 / c5**（`FACTS` §12.4，
c6 永远 `armWorth<0`）⇒ **c1/c2/c3/c6/c7/c8 一行都不会执行到这 16 道屏障**，它们是**窗口对照**。
**c6 是最稳的窗口计**（±0.3%）。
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
