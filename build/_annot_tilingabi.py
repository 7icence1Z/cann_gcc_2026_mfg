# -*- coding: utf-8 -*-
"""给 v2345-veccost / v2343b 两个 NOTES 打上"不可发"横幅，并交叉引用 TILING_ABI_1203.md。"""
import io, os, sys

V2345 = """
---

# 🔴 判决（2026-12-03 21:5x，lead 写）：**本包不发 —— K 走的 offset 48 已被实测证死**

本包把注入组数 `K` 放在 `radius_tiling.h` 的**第 13 格 `probeMode`（offset 48）**，host 写、kernel 用
`tilUb.GetValue(12u)` 读。**这一格不会被搬到 kernel，读到的恒为 0 ⇒ 一发下去四格全无变化。**

证据是同一血统的两发判题机实测（只差 host 一个字符）：

| 发 | host `kProbeMode` | sid | 结果 | `precision_ratio` |
|---|---|---|---|---|
| `v2343-precision-probe` | `0u` | `6b116d2d85ad43bbe0e1ee4a` | 8/8 Pass | 全 1 |
| `v2343b-precision-probe-m1` | **`1u`** | `6b11730d85ad43bbe0f982e7` | 8/8 Pass | 全 1 |

`probeMode == 1` 的代码是**故意破坏输出**的（行 1 全槽写 `1e6`、行 0 空槽写 `qi`）⇒ **跑了必然 WA**。
它没 WA ⇒ 那段一次没执行 ⇒ `td.probeMode` 恒 0。**完整论证与机制见 [`build/TILING_ABI_1203.md`](../../build/TILING_ABI_1203.md)。**

## 判决附带：靶子也换了（不是换个字段重发）

`v2335` 的 c1 机身实测 **3 890 cycle/核**，而 `us4body` 自数向量 op 约 **30 条/核**：
op = 200 cycle ⇒ 30×200 = 6 000 > 3 890（不可能）；op = 10 cycle ⇒ 300 cycle = 机身的 8%（不是杠杆）。
⇒ **"向量 op 单价"这笔账已经被实测机身算术否掉一半，不值得再花一发。**

改测 `AGENTS §0.1` 第三条那个从没被直接测过单价的量：**一次真 V→S 往返**。
见 `ops/radius/v2346-vsprice/`（`constexpr VC_K = 256`，不碰 tiling 结构体）。

## 本包仍然有效的交付物

**`build/veccost_kentry_check.py`** —— 用 g++ 编"入口段 + shim"、直接调 `radius()` 全局入口、读 shim 计数器。
它证明了：**`Δvec = Δbar = K+1` 精确命中（一条都没被优化掉）、`V→S` 只 1 次、五次运行 `out` 逐字节相同、
`bn=20` 时 `20×33=660` 精确、ms 实例零注入。** 这条仪器补了「三门只编 CORE 段、对入口段零覆盖」的盲区，
应改造成 `build/vsprice_kentry_check.py` 继续用。

**⚠️ 它的盲点必须记住**：本地没有平台那一步，**它证明不了 tiling 字段会被搬运**。本包正是死在这一步上。
"""

V2343B = """
---

# 🔴 判决（2026-12-03 21:5x，lead 写）：**反证条件①命中 —— 追加字段不走 tiling**

预登记的判据第一条逐字是：「有格子 `precision_ratio ≠ 1` ⇒ 字段真的送到了 kernel；**全部仍 = 1 ⇒
字段没送到 kernel（或 `if` 分支没进）⇒ 这条 tiling 追加管道不可用**」。实测 **8/8 Pass、全 1、逐字节相同**
⇒ **条件命中。**

`op_host/radius.cpp:180` 从 `0u` 改成 `1u` 是唯一的改动（长度不变，kernel/tiling_h/tiling_key 三个 md5 与父包
`v2343` 逐字节相同），而模式 1 的代码是**故意破坏输出**的：

```
kernel L2835-2838
  Adds(ft, qv, -1.0f, tot8i);  Cast(o0i, ft, ...);     // 行 0：每槽都写 qi（含空槽）
  if (a.probeMode == 1) Duplicate(o1i, (int32_t)1000000, tot8i);   // 行 1：全槽常量
```

**跑了必然 WA。没 WA ⇒ 一次没跑 ⇒ `td.probeMode` 恒 0。**

## 根因

`probeMode` 是 `RadiusTilingData` 的**第 13 格、offset 48**（`static_assert(sizeof == 52u)` 在 kernel L5930、
`offsetof == 48u` 在 L5943，两条都编过了 ⇒ 编译期两侧一致）。**但平台只把 offset 0–47 搬到 kernel**
（最可能是 tiling 长度按 32 B 对齐后 52 → 48）。接线本身没错：`SetTiling` 的
`args_.probeMode = static_cast<int64_t>(td.probeMode);`（kernel L5766）与消费者
`RadiusSmallDirect`（L2303–2950，`if (a.probeMode != 0)` 在 L2834）都在位。

⇒ **完整论证、作废清单、以及今后仪器的三条载体规则见 [`build/TILING_ABI_1203.md`](../../build/TILING_ABI_1203.md)。**

## 这两发（`v2343` / `v2343b`）对下面四个问题**给了零信息**

1. 精度通道活不活 —— **未测到**（探针没开，不是通道坏）。
2. WA 会不会短路掉后续格子 —— **未测到**。
3. WA 下平台还报不报 `precision_ratio` —— **未测到**。
4. `precision` 有几位小数 —— **未测到**。

**⇒ 别再引用这两发去论证其中任何一条。** 它们只证明了一件事：**52 B 结构体的包仍然能 8/8 Pass**
（`v2343` 38.13 / `v2343b` 37.03，两发之间的差是窗口漂移，不是机制）。
"""


def append(path, text):
    if not os.path.exists(path):
        sys.exit("MISSING: " + path)
    old = io.open(path, encoding="utf-8", newline="").read()
    if "lead 写" in old:
        print("[skip] already annotated: " + path)
        return
    if "\r" in old:
        sys.exit("REFUSE: CRLF in " + path)
    new = old.rstrip("\n") + "\n" + text
    if "\ufffd" in new:
        sys.exit("REFUSE: U+FFFD in " + path)
    io.open(path, "w", encoding="utf-8", newline="\n").write(new)
    print("[ok] %s  %d -> %d" % (path, len(old.encode("utf-8")), len(new.encode("utf-8"))))


append("ops/radius/v2345-veccost/NOTES.md", V2345)
append("ops/radius/v2343b-precision-probe-m1/NOTES.md", V2343B)

# 顺带体检 TILING_ABI_1203.md
p = "build/TILING_ABI_1203.md"
raw = io.open(p, "rb").read()
txt = raw.decode("utf-8")
print("[check] TILING_ABI_1203.md bytes=%d CRLF=%d BOM=%s fffd=%s ctrl=%s"
      % (len(raw), raw.count(b"\r\n"), raw[:3] == b"\xef\xbb\xbf",
         "\ufffd" in txt,
         [hex(ord(c)) for c in txt if ord(c) < 0x20 and c not in "\n\t"]))
