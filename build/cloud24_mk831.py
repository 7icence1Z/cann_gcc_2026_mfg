# -*- coding: utf-8 -*-
"""cloud24_mk831.py —— 生成 v831-c6（c6 档块宽 512 -> 256，纯常量，唯一变量）。

血统：ops/radius/v810-rowdma2-nof2（只读，一个字节都不改）
产物：ops/radius/v831-c6/{op_kernel/radius.cpp, op_kernel/radius_tiling.h,
                          op_kernel/tiling_key_radius.h, op_host/radius.cpp}
      以及 v831-c6/NOTES.md（由本脚本写，内容在 NOTES_TEXT）

用法：python -X utf8 -B build/cloud24_mk831.py
"""
import hashlib
import io
import os
import shutil
import sys

SRC = os.path.join("ops", "radius", "v810-rowdma2-nof2")
DST = os.path.join("ops", "radius", "v831-c6")
FILES = [
    os.path.join("op_kernel", "radius.cpp"),
    os.path.join("op_kernel", "radius_tiling.h"),
    os.path.join("op_kernel", "tiling_key_radius.h"),
    os.path.join("op_host", "radius.cpp"),
]

# ===== 唯一变量：c6 档的 NB 常数 512 -> 256（只换一个立即数）=====
OLD_ONE = "? (int64_t)512\n"
NEW_ONE = "? (int64_t)256\n"

ANCHOR_NB = "    const int64_t NB  = ((DD == 2) && (!FP16) && (a.k < 64))"
COMMENT = """\
    // ===== [v831 · 本包唯一变量] c6 档块宽 512 -> 256（只换立即数，0 条新指令）=====================
    //   已判（真机）：v381-nb512 让 c6 **-20.9%**（592.768 -> 469.0 us），v416-nb4096 又把它拉回 841 us
    //   ⇒ c6 的代价**随「每查询扫过的 lane 数」单调**；512 只是当时试到的第一档，不是最优档。
    //   本包把 c6 档压到 256 lane：5 趟算术 + CompareScalar 的形状从 512 lane 变 256 lane（各减半），
    //   建表 `ntab = min(n,NB)` 也从 512 项变 256 项；只有「本 chunk 里最后一条查询的 k 命中落在
    //   [256,512)」时才会多扫一个块（lane 数回到 512 + 一次块头 ≈250 cycle/块，2 chunk × 2 块 = 1 千 cycle
    //   = 0.55 us，可忽略）⇒ 结构上界：**要么快（算术 lane -50%），要么平**，不会量级变慢。
    //   只命中 DD==2 ∧ !FP16 ∧ a.k<64（判题 8 格里只有 c6；c2 同形但 bx>1 走标量臂，进不到本函数；
    //   c4 同 D=2/fp32 但 K>=64 ⇒ 走 GrdChunk<2>::NB=2048，一个字节不动）。
"""

NOTES_TEXT = None  # 由 _notes() 填


def _notes(src_md5, src_bytes, dst_md5, dst_bytes):
    body = """# v831-c6 —— c6 档块宽 **512 -> 256**（纯常量，唯一变量）

## 0. 血统与指纹

| 项 | 值 |
|---|---|
| 血统包 | `ops/radius/v810-rowdma2-nof2`（**只读**，一个字节都没改） |
| 血统内核 md5 / 字节 | `@@SRC_MD5@@` / @@SRC_BYTES@@ B |
| 本包内核 md5 / 字节 | `@@DST_MD5@@` / @@DST_BYTES@@ B |
| 生成器 | `build/cloud24_mk831.py`（`write_bytes`，生成后断言 `b"\\r\\n" not in out`） |
| 判题 sid | **未发炮** |

## 1. 唯一变量（具体到行）

`op_kernel/radius.cpp` **L992**（血统包行号）：

```
    const int64_t NB  = ((DD == 2) && (!FP16) && (a.k < 64)) ? (int64_t)512
                                                           : (int64_t)GrdChunk<DD>::NB;
```
本包把 `(int64_t)512` 换成 `(int64_t)256`，并在同一处上方加注释。

**唯一 diff hunk 就是这一个立即数 + 注释。** 没有新增/删除任何语句、没有新缓冲、没有新屏障、
UB 布局公式一字未动（所有偏移都是 `cur` 的运行时累加，因此**自动随 NB 收缩**：c6 档 UB 末端从 24 832 B 降到约 13 KB）。
⇒ **加代码税 = 0 条指令**（§0.7.5 说"加代码就是税"，本包是"换立即数"，可执行指令数逐条不变）。

## 2. 为什么是这条、不是别的

### 2.1 c6 到底跑哪条路（本包的地基，逐条核过）

| 事实 | 依据 |
|---|---|
| c6 是 fp32 / D=2 / `k<64` / 单批 / `n<8192` / `m` 未测 | `AGENTS.md` §0.3 普查 + v534-nruler（`n<8192`） |
| c6 **不进 cells 臂** | `armWorth = n·(0.156−6/128) − 1400 − n·128/m > 0` 需要 `n > 12 830`，而 c6 的 `n<8192` ⇒ 恒负（`radius.cpp` L1758-1761） |
| c6 **不进 F2 桶臂** | `k=32 < 64` 被它自己的静态闸挡死（v810 已整族删除） |
| ⇒ c6 走 `RadiusGridScan<2,false>`（L1767-1780），本包的 L992 就是它的入口常数 | 路由代码 L1726-1780 |

**`NB` 只在 `RadiusGridScan` 内被引用**（全文件核过：`grep NB` 的消费点全在 L1001-1330 这一函数体内）
⇒ 改它**在编译期就碰不到**另外七个格。

### 2.2 为什么不是"块宽无关"（为什么 512 不是最优）

`v381-nb512`（真机，一刀切 512）：c6 592.768 → **469.0 µs（−20.9%）**；`v416-nb4096`：c6 **841.23 µs**；
`v432-nb512d2` 466.89、`v425-nbshape` 471.47。三发一致 ⇒ **c6 的墙钟随"每查询扫过的 lane 数"单调**。
而 512 只在 D=2 小 K 档生效（c4/c5 被它 +98%/+111%），说明它是**形状门控后的一个档位**，
**从来没人测过这一档的 512 以下**（`v690-nb1024c6` 是往上档，预登记就判它会变慢）
⇒ 本包补的是这条轴上**唯一没测过的方向**。

### 2.3 c6 的账（为什么收益上限只有 ~-17%，别指望 2×）

每核 ≈ `q` 条查询 × 每条：5 趟算术（`Adds/Mul/Adds/Mul/Add`）+ `CompareScalar` + 分段压实 + 逐命中取出。

| 段 | 每查询 cycle（模型） | 本包能不能动 |
|---|---|---|
| 5 趟算术 over `al` lane（512 时 ≈316） | ~34% | **能动（本包就是它，砍半）** |
| `CompareScalar` over `al`（512 时 ≈50） | ~5% | 能动（随 NB 一起砍半） |
| `GatherMask` 压实 + `PIPE_ALL`（每 32-lane 段） | ~24% | 不能（§0.7.7 已判"不是成本项"，且与 NB 无关：命中位置决定段数） |
| 逐命中取出（`sel.GetValue` + `radiusPut2`） | ~37% | **不能**：`m×kk` 是输出本身；写端整族已闭（§0.7.3 v649/v650） |

⇒ 算术是**唯一还在手边**的桶，而它只占 ~1/3 ⇒ 算术砍半的**全局上限 = −17%**。
这就是本包的诚实预期：**c6 424 → 350 µs（−17%）**，不是 2×。

### 2.4 预期增益与均分

- 预期（命中率 15%、`P(fill ≤ 256) ≈ 0.87`）：算术 lane 512→256 ⇒ 每查询省 ≈183 cycle
  ⇒ 每核省 ≈800×183 = 1.5e5 cycle ≈ 81 µs ⇒ **c6 424 → ~350 µs（−17%）**。
- 保守（命中率 10%、`P(fill ≤ 256) ≈ 0.1`）：只剩建表减半（`ntab` 512→256 项）+ 每块头减半 ⇒ **−2%~−4%**。
- 均分：+0.13（乐观）/ +0.03（保守）。**离 +0.5 的发炮门差 4 倍** ⇒ 见 §5 结论。

## 3. 门控条件（逐格交代：c1..c8 谁进新路）

新路 = `RadiusGridScan<DD,FP16>` 里的 `(DD==2 && !FP16 && a.k<64)` 分支（L992 的三元式）。全文件 `NB` 无其它消费者 ⇒ 三条件全不满足的格**连这一行都不经过**。

| 格 | fp16 | D=3 | K≥64 | 单批 | 进不了新路的**硬**理由 |
|---|---|---|---|---|---|
| c1 | 0 | **1** | 0 | 1 | `DD==2` 失败 ⇒ 走 `GrdChunk<3>::NB=2048` |
| c2 | 0 | 0 | 0 | **0** | bx>1 ⇒ `seg` ⇒ 标量 `RadiusScanQuery`（L1803 之后），**不进本函数** |
| c3 | **1** | 0 | **1** | 1 | `FP16` 失败 + `K≥64` 失败（两条都挡） |
| c4 | 0 | 0 | **1** | 1 | **`K≥64` 失败** ⇒ `GrdChunk<2>::NB=2048`（← 最需要注意的一格：它和 c6 同 D=2/fp32/单批，只差 K） |
| c5 | **1** | **1** | **1** | 1 | 三条全挡 |
| c6 | 0 | 0 | 0 | 1 | **唯一命中** |
| c7 | 0 | **1** | 0 | 1 | `DD==2` 失败 |
| c8 | **1** | 0 | 0 | **0** | fp16 + 多批（by>1）⇒ 走 `RadiusGridScan<,true>` 的 2048 档，且 by>1 走标量 |

⇒ **只有 c6 的代码路径变**；其余七格拿到的是**同一个立即数以外的逐字节相同路径**（c4 尤其明确：K≥64 让三元式走另一臂）。
⇒ "零影响"不是期望，是**路由级排他**。

## 4. 预登记判据（读数后不许改）

同一发内自校：`c2` 是窗口计（§0.7.6），`c4/c5` 是本包**必须平**的对照（它们与本包同 D=2/fp32 单批，只差 K）。

| 判据 | 口径 |
|---|---|
| **强正** | c6 **≤ 380 µs**（≥10% 快）且 8/8 Pass ⇒ lane 数主导成立，块宽轴继续往 192/128 走 |
| **弱正** | c6 385~405（−4~−9%）⇒ 只有建表/块头兑现 ⇒ 改走 384 档复测 |
| **零** | c6 410~435 且 c4/c5 逐格平 ⇒ `P(fill≤256)` 很低（命中比 10% 更稀）⇒ 块宽轴到此为止 |
| **反向（作废）** | c6 > 440 ⇒ 多扫一个块的成本 > 算术省下的 ⇒ 块宽轴关闭 |
| **门禁/崩溃** | c4 或 c5 任何变动 ⇒ 说明"K≥64 排他"推错，本包作废 |

## 5. 结论（诚实口径）

- **未发炮**。本包是"c6 块宽轴的下探档"，**不是**能单发的候选：预期均分 **+0.03 ~ +0.13**，
  离 +0.5 门差 4 倍。c6 剩下的钱不在旋钮上：`GatherMask` 压实 + 逐命中取出 已占 ~60%，
  真正的 2× 只能来自 **query-tile 向量化（§0.2 ①）** 或 **按空间重排点（§0.2 ②）**。
- 建议用法：**当同一发里别的 ms 格包已经在跑时**的搭车项（c6 是唯一不受其影响的格），或封存。
- 一切时间数字都是 `[UNVERIFIED]`（本机无 NPU/CANN，只有语义门禁）。
"""
    body = body.replace("@@SRC_MD5@@", src_md5).replace("@@SRC_BYTES@@", str(src_bytes))
    body = body.replace("@@DST_MD5@@", dst_md5).replace("@@DST_BYTES@@", str(dst_bytes))
    return body


def main():
    src_k = os.path.join(SRC, "op_kernel", "radius.cpp")
    raw = open(src_k, "rb").read()
    if b"\r\n" in raw:
        raise SystemExit("SRC 含 CRLF，拒绝继续")
    text = raw.decode("utf-8")
    src_md5 = hashlib.md5(raw).hexdigest().upper()
    src_bytes = len(raw)

    if text.count(OLD_ONE) != 1:
        raise SystemExit("anchors[one] 命中 %d 次（必须 1）" % text.count(OLD_ONE))
    if text.count(ANCHOR_NB) != 1:
        raise SystemExit("anchors[anchor_nb] 命中 %d 次（必须 1）" % text.count(ANCHOR_NB))

    out = text.replace(OLD_ONE, NEW_ONE, 1)
    out = out.replace(ANCHOR_NB, COMMENT + ANCHOR_NB, 1)
    if out == text:
        raise SystemExit("替换后与原文相同，没改到东西")

    blob = out.encode("utf-8")
    if b"\r\n" in blob:
        raise SystemExit("产物含 CRLF，拒绝落盘")

    # 目录：整包复制（4 个文件，其余一个字不改）
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    for rel in FILES:
        if not os.path.isfile(os.path.join(DST, rel)):
            raise SystemExit("缺文件: " + rel)
    # 只覆盖内核
    dst_k = os.path.join(DST, "op_kernel", "radius.cpp")
    with open(dst_k, "wb") as f:
        f.write(blob)

    # 回读校验
    back = open(dst_k, "rb").read()
    if back != blob:
        raise SystemExit("回读不一致")
    if b"(int64_t)512" in back:
        raise SystemExit("旧常数还在")
    if b"\r\n" in back:
        raise SystemExit("回读含 CRLF")

    dst_md5 = hashlib.md5(back).hexdigest().upper()
    dst_bytes = len(back)

    notes = _notes(src_md5, src_bytes, dst_md5, dst_bytes)
    with open(os.path.join(DST, "NOTES.md"), "wb") as f:
        f.write(notes.encode("utf-8"))

    # 打印
    print("SRC  %s  %s  %d B" % (SRC, src_md5, src_bytes))
    print("DST  %s  %s  %d B" % (DST, dst_md5, dst_bytes))
    print("delta bytes  %+d" % (dst_bytes - src_bytes))
    print("CRLF in dst = %d" % back.count(b"\r\n"))
    print("lines = %d" % back.count(b"\n"))
    for rel in FILES:
        p = os.path.join(DST, rel)
        h = hashlib.md5(open(p, "rb").read()).hexdigest().upper()
        print("  %-34s %s  %d B" % (rel, h, os.path.getsize(p)))
    print("NOTES.md %d B" % os.path.getsize(os.path.join(DST, "NOTES.md")))
    print("RESULT: WROTE v831-c6 (NB 512 -> 256 for DD==2 && !FP16 && k<64)")


if __name__ == "__main__":
    sys.exit(main())
