# -*- coding: utf-8 -*-
"""v519-ubref 判决：门内复核改读 UB ⇒ 稠密三格纹丝不动（GM 重读本来就免费），fp16 小格被 PIPE_ALL 打坏。

同时修两个发炮基础设施缺陷：
  ① `Set-Content -Encoding utf8`（PS 5.1）会写 BOM ⇒ 队列首项变成 '\\ufeffv519-ubref'；
  ② `unfired()` 在 NOTES.md **路径不存在**时返回 False ⇒ 被上层当成"已有 sid，视为已发"，
     于是整条队列既不发也不弹（2026-11-22 02:43 就这样白丢了一个整点）。
"""
import io
import os

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

note = """

## 6. 判决：**8/8 Pass，但均分 22.56（−1.90）⇒ 机制被否，本条闭合**

sid `6b01e70d85ad43bbe0e0cdc3`，2026-11-22 02:48:5x。同刻 tbest `[5.810, 4.673, 35.377, 103.879, 75.487, 58.321, 6.047, 4.947]`。

| 格 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 均分 |
|---|---|---|---|---|---|---|---|---|---|
| v519 µs | 18.387 | 15.817 | 71.592 | **1331.316** | **928.520** | **422.316** | **20.487** | **18.640** | — |
| t/tbest | 3.16× | 3.38× | 2.02× | 12.82× | 12.30× | 7.24× | 3.39× | 3.77× | — |
| 分 | 26.03 | 24.96 | 36.52 | 13.72 | 13.91 | 17.00 | 24.94 | 23.41 | **22.56** |
| v518 同刻分 | 26.64 | 26.06 | 37.41 | 13.71 | 14.41 | 16.99 | 31.71 | 29.28 | 24.46 |
| Δ分 | −0.61 | −1.10 | −0.89 | **+0.01** | −0.50 | **+0.01** | **−6.77** | **−5.87** | **−1.90** |

**两件事同时被钉死：**

1. **稠密三格的逐点标量 GM 重读本来就是免费的。** 每条查询 2048 点 × DD 次 GM 标量读被整段删掉，
   c4 只动 **−0.39 µs（−0.03%）**、c5 −0.66、c6 −0.33（都在 ±0.02% 量级）。
   ⇒ 加上 v514（缩 `QM` 反而 −2.03），这是**第二次独立证据**：c4/c5/c6 **不是标量受限**，
   它们的钱只在**字节**或**点**上。「把标量循环削薄」这一族对 ms 三格**永久关闭**。
   （顺带解释了为什么删得掉：块门一开就填满 `K`，`cnt[q] == kk` 早退 ⇒ 复核段本来就只跑很小一段。）
2. **fp16 小格对「每块一次 `PipeBarrier<PIPE_ALL>`」极其敏感。** c7 `14.477 → 20.487`、c8 `13.173 → 18.640`
   —— 两格各多 **~5.5~6 µs**，而它们的块数只有个位数 ⇒ **一次全屏障 ≈ 1.5 µs**。
   这是本项目第一次把"屏障"单独定价，也说明 c7/c8 的 14 µs 里有相当一部分是**串行化**，不是算力。
   ⇒ 新的（未打的）假设：把 `RadiusVecGateScanHalf` 里那一对 `SetFlag<V_S>/WaitFlag<V_S>`
   收窄成只覆盖真正需要的那一段，c7/c8 有可能各拿回 2~3 µs。

## 7. 发炮基础设施：02:43 那一次"静默跳过"的原因（已修）

- 根因①：`Set-Content -Encoding utf8` 在 PS 5.1 上**写 BOM** ⇒ 队列首项读成 `\\ufeffv519-ubref`。
- 根因②：`_fire_due.py` 的 `unfired()` 在 `ops/radius/<pkg>/NOTES.md` **不存在**时 `return False`，
  而调用方把 False 解释成"已有 sid ⇒ 视为已发" ⇒ **既不发、也不弹队列**，只打一行字。
  两个根因串起来 = 白丢一个整点。
- 修法：队列一律用 Python `io.open(..., encoding="utf-8")` 写（不写 BOM）；
  `pending()` 剥掉 `\\ufeff`；`unfired()` 对缺失 NOTES 改成 `return True`（宁可按"未发"处理，让人看见）。
"""

p = os.path.join(REPO, "ops", "radius", "v519-ubref", "NOTES.md")
s = io.open(p, encoding="utf-8").read()
io.open(p, "w", encoding="utf-8", newline="").write(s.rstrip("\n") + "\n" + note)
print("v519 NOTES updated")

rep = os.path.join(REPO, "build", "research", "armmap", "REPORT.md")
s2 = io.open(rep, encoding="utf-8").read()
add = """

## 12. v519 判决：稠密三格的逐点 GM 重读是免费的（第二次独立否定"标量受限"）；屏障一次 ≈ 1.5 µs

删掉每条查询 2048 点 x DD 次 GM 标量重读：c4 `1331.709 -> 1331.316`（−0.03%）、c5 −0.66、c6 −0.33。
⇒ 与 v514（缩 QM ⇒ −2.03）合起来，**c4/c5/c6 的钱只在字节或点上**，"削薄标量循环"整族关闭。
同一发里每块多一次 `PipeBarrier<PIPE_ALL>`：c7 `14.477 -> 20.487`、c8 `13.173 -> 18.640`
⇒ **一次全屏障 ≈ 1.5 µs**，fp16 小格的钱有一部分是串行化，不是算力。
下一发（v520-tab2x）改用"加倍 + 看 Δ"给**每核固定建表**定价。
"""
io.open(rep, "w", encoding="utf-8", newline="").write(s2.rstrip("\n") + "\n" + add)
print("REPORT updated")

# ---------- 修 _fire_due.py ----------
fd = os.path.join(REPO, "build", "_fire_due.py")
t = io.open(fd, encoding="utf-8").read()

o1 = """    for line in io.open(QUEUE, encoding="utf-8").read().split("\\n"):
        s = line.split("#")[0].strip()"""
n1 = """    for line in io.open(QUEUE, encoding="utf-8").read().split("\\n"):
        # [2026-11-22 02:5x] PS 5.1 的 `Set-Content -Encoding utf8` 会写 BOM ⇒ 首项变成 '\\ufeffv519-ubref'，
        #   于是 NOTES 路径不存在 ⇒ 被当成"已发"而静默跳过。这里无条件剥掉 BOM。
        s = line.split("#")[0].replace("\\ufeff", "").strip()"""
assert t.count(o1) == 1, "pending anchor"
t = t.replace(o1, n1, 1)

o2 = """    notes = os.path.join(REPO, "ops", "radius", pkg, "NOTES.md")
    if not os.path.exists(notes):
        return False"""
n2 = """    notes = os.path.join(REPO, "ops", "radius", pkg, "NOTES.md")
    if not os.path.exists(notes):
        # [2026-11-22 02:5x] 原来 return False ⇒ 上层当成"已有 sid、视为已发"，既不发也不弹队列。
        #   包名写错（含 BOM/typo）时这是最坏的行为。改成 True：按"未发"处理，让人看见。
        print("!! 警告：%s 的 NOTES.md 不存在（包名打错了？）⇒ 按未发处理" % pkg)
        return True"""
assert t.count(o2) == 1, "unfired anchor"
t = t.replace(o2, n2, 1)

io.open(fd, "w", encoding="utf-8", newline="").write(t)
print("_fire_due.py patched")
