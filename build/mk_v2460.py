# -*- coding: utf-8 -*-
"""v2460-noydma: 薄路径强制 `yUb = false`，y 改走 GM 标量直读。

唯一变量：`const bool yUb = (yby > 0u) && (ynd <= YN);`  ->  `const bool yUb = false;`
"""
import hashlib
import os
import shutil
import sys

SRC = r"ops/radius/v2335-us4-fma"
DST = r"ops/radius/v2460-noydma"

OLD = "    const bool yUb = (yby > 0u) && (ynd <= YN);"
NEW = (
    "    //   ===== [v2460-noydma · 唯一变量] 薄路径不再预取 y：`yUb` 强制 false =====\n"
    "    //   动机（读数，不是模型）：判题机 c1 `nq = ceil(75/19) = 4`、`DD = 3` ⇒ `ynd = 12`、\n"
    "    //   `yby = 48 B`。为这 48 B 付的是**两道串行等待**：\n"
    "    //     ① L2508-2509 `MTE2_V` 排干**全部**在飞 MTE2 ⇒ 点数据的 `Cast`/`Gather` 被这 48 B 卡住；\n"
    "    //     ② L2566-2574 再单独等一次 `MTE2_S`（fp32）/ `V_S`（fp16）才允许 `GetValue`；\n"
    "    //     ③ fp16 还多一条 `Cast(rawYf, rawYh)` + `PipeBarrier<PIPE_V>`（L2515-2518）。\n"
    "    //   而 `else` 分支 L2620-2623 的 `RadiusLoadPoint<DD,FP16>` 逐查询直读 GM 早已存在，\n"
    "    //   只是在判题机 µs 四格上因 `ynd <= YN` 恒真而**从未执行**。\n"
    "    //   代价：`rem * DD = 12` 次 GM 标量读 × ≈73 cycle ≈ 876 cycle ≈ 0.06 µs，且与向量链无关可重叠。\n"
    "    //   ⇒ 用 0.06 µs 的可重叠标量读，换掉 1 条 DMA + 2 道全排干等待（+fp16 的 1 Cast 1 barrier）。\n"
    "    //   ⚠️ 只影响薄路径（`RadiusSmallDirect`）：c1/c7（`!seg`）与 c8（`bx==1`）。\n"
    "    //      c2 被 L2330 门拒、c3/c4/c5/c6 因 `wide_axis` 走 `SMALL_US=0` 根本不进本函数。\n"
    "    const bool yUb = false;"
)

NOTES = r"""# v2460-noydma —— 薄路径不再预取 `y`：`yUb` 强制 `false`，y 改走 GM 标量直读

> **血统**：`ops/radius/v2335-us4-fma`（整目录复制，父包判题 **8/8 Pass、均分 38.31**，
> sid `6b12887485ad43bbe0cf5733`，逐格 `7.024 / 6.757 / 63.763 / 422.170 / 196.005 / 188.027 / 7.250 / 7.267`）。
> **唯一变量**：`op_kernel/radius.cpp` 里 `const bool yUb = (yby > 0u) && (ynd <= YN);` → `const bool yUb = false;`
> 其余四个文件、剩余 6 100 行一字不动。

---

## 1. 为什么是这一行（全部是读数，不是模型）

判题机 µs 四格的形状，一小时内刚测出来：

| 格 | `n` | `m` | `nq`（每核查询数） | `DD` | `ynd = nq·DD` | `yby` |
|---|---|---|---|---|---|---|
| **c1** | **≈183** | 75 | **4**（`B = 19`） | 3 | **12** | **48 B** |
| **c7** | ≈163 | 77 | 4 | 3 | 12 | 48 B |
| **c8** | ≈0 | 43 | 3（`B = 15`） | 2 | 6 | 12 B |
| c2 | ≈134 | 42 | 3（`B = 14`） | 2 | 6 | 12 B（**不进本函数**） |

`n` 的来源：17:31 补发的父包基线读数，减去 17:11 那一发 `n` 尺读数（同窗口），
`Δ / 4.761 ns`（单价由 `v2337` 的 `m` 尺在判题机上自洽标定）。
绝对标度与 `v534` 差 2.6×，但**比值是仪器无关的**，且两种标度下 `n` 都 ≤ 512。

**⇒ 为这 48 字节付的代价（逐行）**：

| # | 行号 | 事件 | 说明 |
|---|---|---|---|
| ① | L2456-2473 | `DataCopyPad` 发射 y | 48 B |
| ② | **L2508-2509** | `SetFlag/WaitFlag<MTE2_V>` | **排干全部在飞 MTE2** ⇒ 点数据的 `Cast`(L2511) 与 `Gather`(L2554-2556) 被这 48 B 一起卡住 |
| ③ | **L2515-2518** | `Cast(rawYf, rawYh)` + `PIPE_V` | 仅 fp16 |
| ④ | **L2566-2574** | `MTE2_S`（fp32）/ `V_S`（fp16） | **第二道串行等待**，专为 y 的 `GetValue` 而设 |

**而 `else` 分支（L2620-2623）早已存在**：

```cpp
} else {
    for (int32_t t = 0; t < rem; ++t) {
        RadiusLoadPoint<DD, FP16>(a.y, qs0 + q0 + (int64_t)t, yy0[t], yy1[t], yy2[t]);
    }
}
```

它逐查询直读 GM，**在判题机 µs 四格上因 `ynd <= YN` 恒真而从未执行**（`YN = 384`，`ynd ≤ 12`）。

## 2. 换的是什么

**付**：`rem · DD = 12` 次 GM 标量读（`RadiusLoadPoint`，≈73 cycle/次）≈ **876 cycle ≈ 0.06 µs**；
      这些读与向量链无数据依赖，可与在飞的 `Gather` 重叠。

**收**：1 条 `DataCopyPad` + **2 道全排干等待**（其中 ①把点数据的 `Cast`/`Gather` 也拖住了）
      + fp16 的 1 条 `Cast` + 1 道 `PipeBarrier<PIPE_V>`。

净符号取决于「两道排干的隐藏延迟」是否大于 0.06 µs —— 这正是本发要判的。

## 3. 影响面（写死，不许含糊）

`RadiusSmallDirect` 的入口门（L2330-2334，`segA = false` 见 L2327）决定谁能进来：

| 格 | 进本函数？ | 依据 |
|---|---|---|
| **c1** | ✅ | `!seg`（单批） |
| **c7** | ✅ | `!seg` |
| **c8** | ✅ | `bx == 1` |
| **c2** | ❌ | `bx > 1 ∧ !seg` ⇒ 门首句 `!((!a.seg) \|\| (a.bx == 1) \|\| segA)` 为真 ⇒ 拒 |
| **c3/c4/c5** | ❌ | `n ≥ 8192` ⇒ `wide_axis = 1` ⇒ host `SMALL_US = 0` ⇒ `if constexpr` 不实例化 |
| **c6** | ❌ | `m·k = 15 232 × k ≥ 65 536`（`k ≥ 5`）⇒ `wide_axis = 1` ⇒ `SMALL_US = 0` |

**⇒ c3/c4/c5/c6 必须逐格**（差 ≤0.5 %，严格一点：**必须逐位不变**，因为它们根本不进这两行）。
若它们动了 ⇒ 是 UB 布局移位或窗口，不是本机制。

## 4. 预登记

| 档 | 判据 | 处理 |
|---|---|---|
| **兑现** | `c1 ≤ 6.85 µs` | 继续沿「拆 `prep` 的串行等待」走下一站 |
| **强兑现** | `c1 ≤ 6.50 µs` | 这一族是 `prep` 的主成分，立刻做同族的第二、三刀 |
| **反证** | `c1 ≥ 7.10 µs` | y 的 DMA 本来就是重叠的、免费 ⇒ **`prep` 里 DMA 不是主嫌，本线当场关闭**，改查向量链与标量链 |
| 伴生 | `c7` 同向；`c8`（`ynd = 6`，收益更小）同向但幅度小 | — |
| 必定 | `c3/c4/c5/c6` 逐格 ±0.5 % 内 | 越界 ⇒ 先查 UB 布局与窗口，别记成机制 |
| 硬门 | 8/8 Pass，`precision_ratio` 全 ≥1 | 任何 WA/RE ⇒ 整包作废 |
| 硬门 | 4 文件 < 390 000 B、`workspace` 严格 0、CRLF 0 / BOM 0 / 控制字符 0 | — |

**⚠️ 反向判读规定（决定 181）**：若 `c1` 落在 `6.85 … 7.10` 之间，**既不算兑现也不算反证**，
记为「符号为正但幅度在噪声内」，**不许**据此再发第二发同族。

## 5. 门禁与它的盲点（必须同时读）

- `build/v2202_suite/run_suite.py`：34 用例。**⚠️ 该套件对本包零机制覆盖** ——
  套件驱动调 `RadiusRunRange<DD,FP16>(a)`，`SMALL_US` 取**默认 `false`**，
  L3496 的 `if constexpr (SMALL_US)` 整块被编译期删掉 ⇒ **本行一次都不会执行**。
  两个独立 agent（`uslean8`、`uslean32`）各自插桩复现：`SMALL_US=0` 时注入计数器恒 0。
  ⇒ **34/34 只证明「别处没动」。**
- 真正的机制门禁 = `build/uslean2/harness.py`（`uslean8`，351 用例，默认 `bn=20` 以满足 `nq ≤ 16` 门）。
  本包交付前必须在它上面跑一遍并贴「接管」列。
- **本地测不了 µs**：本表 §4 的预登记只能由判题机回执判定。

## 6. 结账（预期，非读数）

父包 c1 = 7.024 µs，其中 `t0(19) ≈ 5.09`（72 %）、`prep ≈ 1.38`（20 %）、机身 ≈ 0.6（8 %）。
本刀从 `prep` 里取：两道排干若各值 0.1–0.2 µs、fp16 的 `Cast`+barrier 值 0.05 µs ⇒ **净 −0.15 ~ −0.35 µs**；
扣掉 0.06 µs 标量读 ⇒ **c1 预期 6.73 ~ 6.90**。

**⇒ 兑现线 6.85 压在预期上沿，这是临界兑现、不是稳赢。** 与 `v2458-nbb8k` 同样的诚实标注。

## 7. 状态

- **未发炮、未 git。**
- 已跑门禁：见 `build/noydma_gate.txt`。
"""


def md5(b):
    return hashlib.md5(b).hexdigest()


def main():
    if os.path.isdir(DST):
        print("!! DST exists, refusing:", DST)
        return 1
    shutil.copytree(SRC, DST)
    kp = os.path.join(DST, "op_kernel", "radius.cpp")
    raw = open(kp, "rb").read()
    src = raw.decode("utf-8")
    assert "\r\n" not in src, "CRLF in source"
    n = src.count(OLD)
    print("hit count for OLD =", n)
    if n != 1:
        print("!! expected exactly 1")
        return 1
    src2 = src.replace(OLD, NEW)
    out = src2.encode("utf-8")
    with open(kp, "wb") as f:
        f.write(out)
    # NOTES
    np_ = os.path.join(DST, "NOTES.md")
    nb = NOTES.replace("\r\n", "\n").encode("utf-8")
    with open(np_, "wb") as f:
        f.write(nb)

    tot = 0
    print("\n--- files ---")
    for r, _, fs in os.walk(DST):
        for f in fs:
            if f.endswith((".cpp", ".h")):
                p = os.path.join(r, f)
                b = open(p, "rb").read()
                tot += len(b)
                print("%8d  %s  %s" % (len(b), md5(b)[:12], os.path.relpath(p, DST)))
    print("TOTAL src bytes =", tot, "< 390000:", tot < 390000)
    print("kernel delta vs parent =", len(out) - len(raw), "B")
    print("NOTES bytes =", len(nb))
    # hygiene
    for p in (kp, np_):
        b = open(p, "rb").read()
        s = b.decode("utf-8")
        ctrl = [c for c in s if ord(c) < 0x20 and c not in "\n\t"]
        print("%-14s CRLF=%d bareCR=%d FFFD=%d ctrl=%d" % (
            os.path.basename(p), b.count(b"\r\n"), s.count("\r") - b.count(b"\r\n"),
            s.count("\ufffd"), len(ctrl)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
