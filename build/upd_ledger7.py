import io, os
p = "ops/radius/LEDGER.md"
t = io.open(p, encoding="utf-8").read()
if "v115" in t and "0.70" in t.split("## 04:05")[-1]:
    print("skip"); raise SystemExit
add = """
---

## 04:05 三枪结果汇总（v117b / v115）+ 方向判断

| 变体 | 语义 | case1 | case2 |
|---|---|---|---|
| v117b | 后缀窗 + 向量块（无剔除） | **0.955625 WA**，27.860 µs | Skipped |
| v115 | 后缀窗 + **批内号剔除** | **Pass**，36.637 µs | **0.70（历史最高）** |

**v117b 的 0.9556 是本晚最重要的诊断读数**：向量路径把 case1 从 Pass 打成 WA，但耗时从 42.6 → 27.86 µs（1.53×）。
错 213/4800 个元素（= 4800−4587）。两份独立只读审计同时定位到同一根因：

> 解交错 chunk 循环复用 `raw` 暂存区，只插了 `MTE2_V`，**缺 `V→MTE2`（WAR）反向同步**；
> `PipeBarrier<PIPE_V>` 不覆盖 MTE2↔V 依赖 ⇒ 上一块 `Gather`（向量读 raw）未完成时下一块 `DataCopy` 已覆盖
> ⇒ 部分点坐标被隔壁 chunk 顶掉 ⇒ 每个受影响 query 丢 1 个 first-K 命中 ⇒ 行左移
> ⇒ 约 3 元素/query × 约 70 query ≈ **213**（与实测吻合）。

本地永远抓不到：`build/vec_shim.h` 把 `SetFlag/WaitFlag/PipeBarrier` 全实现成空语句、`DataCopy` 是瞬时原子拷贝
（AGENTS §4.1 那类真机专属坑）。**v133 = v117b + 该对 flag + 精确复核**，已 645/645 全绿待发。

**v115 = 0.70 是 case2 历史最高**，比 v84（0.669）高 0.03（在 σ≈0.1 噪声内，不足为凭），
但它与 v114（全局剔除 0.519）、v116（局部 j 0.431）一起给出的弱信号是：
**剔除项需要存在，且形式应为批内号；"全局 j==i" 与 "j 直接当局部号" 都过度剔除。**
配合 AGENTS §6 契约清单里的「**禁止跨 batch 配对**」，窗族上"闭合批窗"更符合题面 ⇒ 下一批该打的是
**闭合窗 × 剔除形式** 的空白格（v125 = 闭合+全局，已全绿未发；v134 = 闭合+局部，待建）。

## v117b 修复后的预期（v133）

- case1 恢复 Pass、28~32 µs ⇒ case1 分数 20.8 → 约 26（`score_c=100/(1+ln(t/9.16)/ln1.5)`）。
- 若仍 WA 且错元素仍 ≈213 ⇒ 根因不在同步，下一嫌疑是 `WholeReduceMax` 多 repeat 的 `dstRepStride=1` 单位
  （本仓唯一实证只做过 repeatTimes=1）与 `Gather` count 的 32 B 落地；诊断手段：门控强制全开只留逐元素判据。
"""
io.open(p, "w", encoding="utf-8", newline="\n").write(t.rstrip("\n") + "\n" + add)
print("\u53f0\u8d26\u884c\u6570:", len(io.open(p, encoding="utf-8").read().splitlines()))
