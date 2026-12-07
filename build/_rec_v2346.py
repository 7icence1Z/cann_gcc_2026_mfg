# -*- coding: utf-8 -*-
import io, os, sys

P = "ops/radius/v2346-vsprice/NOTES.md"
ADD = """
---

# ✅ 发炮读数（2026-12-03T22:18:20，`sid 6b117a2b85ad43bbe015cd1c`，8/8 Pass，gap 30.33 分）

## 结论：**一次真 V→S 往返 ≈ 85 cycle**，`qvs` 族因此关闭

| 格 | `v2335` 基线 µs | 本发 µs | Δ µs | Δ cycle /核 |
|---|---|---|---|---|
| c1 | 7.170 | **19.144** | **+11.974** | 21 553 |
| c7 | 7.177 | **19.227** | **+12.050** | 21 690 |
| c2 | 6.683 | **18.780** | **+12.097** | 21 775 |
| c8 | 6.917 | **19.214** | **+12.297** | 22 135 |

**四格 Δ 相差 < 2.7 %，而 `VC_K = 256` 是编译期常量、注入点在**每核入口一次**（不在查询循环里）
⇒ 这正是"固定次数 × 固定单价"应有的形状，不是窗口漂移。**

反解（每一次迭代 = 1 条 `Adds(256 lane)` + 1 次 `SetFlag<V_S>` + 1 次 `WaitFlag<V_S>` + 1 次 `GetValue`（UB 标量读））：

```
Δ 均值 = 12.105 µs
× 1.8 GHz = 21 788 cycle
÷ 256 次 = 85.1 cycle / 次
```

其中 `Adds` 256 lane ≈ 4 (issue) + 延迟、`GetValue` ≈ 7.4 ⇒ **V→S 同步本身 ≈ 65–75 cycle，整条依赖链 85 cycle。**

## 为什么这杀死了 `qvs`

`qvs` 的设计目标是"把 V→S 从每查询一次降到每批一次"。c1 是 **985 cycle/查询**、每核 3.95 条查询：

```
即使每查询有 4 次往返 = 4 × 85 = 340 cycle = 985 的 34.5 %（上限）
把 T=16 铺满、往返降到 1 次 ⇒ 每核节省 ≤ 3 × 85 = 255 cycle
浏览器机身 2.161 µs × 1.8 GHz = 3 890 cycle /核 ⇒ 节省 ≤ 6.6 %
⇒ 每格 ≤ 0.14 µs
```

**⇒ 收益上限 0.14 µs/格，而实现风险是整个薄路径重写 + 32 B 对齐死结。不值一发。**
（`v2350-qvs4` 独立地卡在同一个结论上：全批一次 `GatherMask` 之后，把第 `t` 段搬进第 `t` 行的源基址
`tmpf[cur]` 里 `cur` 是任意值 ⇒ 非 32 B 对齐 ⇒ 四条替代全部算死。**两条独立理由，族关闭。**）

## 附带：ms 四格的漂移（**不是机制**）

c3 `64.311 → 65.199`（+0.89）、c4 `422.002 → 425.457`（+3.46）、c5 `196.424 → 208.531`（**+12.11**）、c6 `187.501 → 192.947`（+5.45）。

`if constexpr (SMALL_US)` 对 ms 四格整段不实例化（本地 checker 已验证 `ms` 实例 delta 全 0），
**⇒ 这四个差值全部是窗口漂移，不是注入。** ⚠️ 其中 **c5 的 +12.11 与 µs 四格的 Δ 撞在同一个数上，纯属巧合**，
不许当成"c5 也跑了注入"的证据 —— 反证很简单：若 c5 跑了 256 次注入，Δ 应与 c1 一样是 12.1，
但 c3/c4/c6 分别只有 0.9/3.5/5.4，它们与 c5 同属 `SMALL_US == 0` 的同一份实例。

## 这一发同时确认的两件结构事实

1. **`SMALL_US` 真在切两套机身**：µs 四格被注入、ms 四格不受影响 ⇒ 模板轴 `(DT_X, SMALL_US, USE_CSR)` 是活的载波。
2. **编译期 `constexpr` 是唯一可靠的探针载波**（对比：`v2343`/`v2343b` 用 tiling offset 48 的两次全部无效，
   见 [`build/TILING_ABI_1203.md`](../../build/TILING_ABI_1203.md)）。
"""

raw = io.open(P, "rb").read()
if b"\r\n" in raw:
    sys.exit("REFUSE CRLF")
txt = raw.decode("utf-8")
if "已发炮读数" in txt or "✅ 发炮读数" in txt:
    print("[skip] already recorded")
else:
    new = txt.rstrip("\n") + "\n" + ADD
    if "\ufffd" in new:
        sys.exit("REFUSE fffd")
    io.open(P, "w", encoding="utf-8", newline="\n").write(new)
    print("[ok] %s %d -> %d" % (P, len(raw), len(new.encode("utf-8"))))
