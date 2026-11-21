# -*- coding: utf-8 -*-
"""把「写端天花板仪器已就绪」写进 PORTAL_STATE §4（人只要粘一行 cookie，就能一条命令拿到读数）。"""
import io

P = "build/devlab/notes/PORTAL_STATE.md"
t = io.open(P, encoding="utf-8").read()
tail = u"""
### 4.1 ✅ 仪器已经做好了（2026-11-22 07:2x，**零额度、离线可验**）——粘完 cookie 只剩三条命令

**包**：[`ops/radius/v532-probe-wr511`](../../../ops/radius/v532-probe-wr511/NOTES.md)（devlab 专用孪生，**永不提交判题**）。

**它解决的问题**：`WRITEEND_CLOSED.md` 的三连负只证明「攒批这个机制不行」，**没量过写端的天花板**。
在花判题额度赌写端之前，先在 `v511` 上把写流量整体跳过，读出「写端占多少」：
- **< 3%** ⇒ 写端永久关闭（连 cube 之外的最后一条也关），`WRITEEND_CLOSED` 从「三连负」升级为「上限已量」；
- **> 10%** ⇒ 值得一次真机 A/B 走到发炮；
- **3–10%** ⇒ 只记录，不单独开线。

**怎么做的**：`build/devlab/wr/wr511_mk.py` 给 `v511-f2cast` 加第 4 个 attr `diag`（tiling 末尾追加 `uint32_t diag`），
**10 条 patch 每条断言 `count == 1`**：`bit0` 跳过命中写（两处 `RadiusPut2` 调用点，加条件前缀，不新增语句块）、
`bit1` 跳过空槽 `(-1,-1)` 填充（两个收尾循环起点推到 `kk`，整段不执行）。**其余一字未改。**

**离线上已经验过的（这一步不用 cookie）**：
- `_suite_vec.py v532-probe-wr511` ⇒ **PASS 29/29**（孪生自己 A 列标量链 / B 列向量臂逐字节相同）；
- **更强的一步**：`build/devlab/wr/wr511_diff.py` 把孪生与 `v511` 的 29 个用例落盘逐个 `cmp`
  ⇒ **29/29 逐字节相同** ⇒ **`diag == 0` 时这具孪生就是 `v511` 本身**，仪器合格。
  （`_suite_vec` 只证「自己内部一致」，这一步才证「就是 `v511`」。）

**粘完 cookie 之后只跑三条**（远端目录与 `wr_stage.py` 共用，会覆盖 v373 那具孪生，需要时重新 `up`）：

```
python -B build/devlab/wr/wr511_stage.py up
python -B build/devlab/wr/wr511_stage.py build
python -B build/devlab/wr/wr511_stage.py run 30 0,1,2,3
```

`run` 的四臂 = `0` 基 / `1` 无命中写 / `2` 无空槽填充 / `3` 全跳过；driver 每个形状打 median。

**三条判据（缺一条读数就作废）**：
1. **`0` 臂 OUTBIN 必须与 `v511` 真机 OUTBIN 逐字节相同** —— 离线那 29/29 是 shim，**不是真机**；
2. **median ≥10 轮 × 30 reps**，四臂都跑；
3. **`1 + 2 ≠ 3`** 说明两段写有耦合（例如空槽填充给命中写让出了 UB 槽位），**先解释再采信**。

**还没验的（诚实标注）**：host 侧第 4 个 attr 的管线（`GetInt(3)` / OpDef 注册 / tiling 赋值）**只过了生成器的 `count == 1` 断言，
没有过任何编译器** —— `_suite_vec` 只编内核 TU，不编 host。所以 `build` 那一步是第一次真编译，**失败是正常结果之一**，
失败就先修 host 三条 patch 再谈 A/B。
"""
if u"### 4.1 ✅ 仪器已经做好了" not in t:
    t = t.rstrip() + "\n" + tail
    io.open(P, "w", encoding="utf-8", newline="\n").write(t)
    print("PORTAL_STATE §4.1 added")
else:
    print("already present")
