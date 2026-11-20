# -*- coding: utf-8 -*-
import io
P = "ops/radius/SHOTS.md"
s = io.open(P, encoding="utf-8").read()
ADD = """
---

## 本夜 16 炮的读数索引（2026-11-17，**用例 2 的 precision**）

> 上表只记"开了几炮"；这里记"每炮读到了什么"。**权威逐炮表在 [`LEDGER.md`](LEDGER.md) 第 399 行起**
> （带 submissionId 与判读）。用例 2 的 golden **每炮重新随机**，同族两炮可差 0.02–0.40，
> 所以这张表**只能用来排除假设**；唯一可信的读数是 `1.0`。

| 时间 | 变体 | 用例 1 | 用例 2 precision | 判读 |
|---|---|---|---|---|
| 00:30:39 | v111-xbatch-skip | Pass 56.324 µs | 0.3875 | px **查询窗** + 全局剔除：两条都错 |
| 01:00:58 | v114-suffixskip | Pass 52.798 µs | 0.51875 | 后缀窗 + 全局剔除 ⇒ 比不剔除低 0.15 |
| 01:31:18 | v116-suffixlocalj | Pass 49.473 µs | 0.43125 | row1 写批内号 ⇒ 位置命中率崩 |
| 02:01:37 | v118-ringsweep | Pass 52.501 µs | 0.3875 | 环形扫描 ⇒ 多出来的命中不是 golden 要的 |
| 02:31:56 | v120-yframej | Pass | 0.38125 | y 框窗 + 批内 j ⇒ 当夜最低（与 v142 同值） |
| 03:02:15 | v128-capfill | Pass | 0.33125 | 压填充率到 15 槽 ⇒ **低于"全空"0.54375**，绝不能少填 |
| 03:32:33 | v117b-vec-suffix | **WA** 0.955625，27.860 µs | Skipped | 向量路径把用例 1 打成 WA（1.53× 提速但不对） |
| 04:02:52 | **v115-suffixlocal** | **Pass 36.637 µs** | **0.70** ← 历史最高 | 后缀窗 + 批内剔除 = 当前最佳交付物 |
| 04:33:11 | v133-vecsync | **WA** 0.955625，36.698 µs | Skipped | WAR 同步 + 精确复核后仍 WA ⇒ 向量化路线整段受阻 |
| 05:03:31 | v135-fillprobe10 | Pass | 0.435625 | 10 槽探针（反解填充分布，`r` 恰为 10 时逐位吻合） |
| 05:33:49 | v125-closedglobal | Pass 50.692 µs | 0.48125 | 契约字面的闭合窗 + 全局剔除 ⇒ 不如 v115 |
| 06:04:08 | v142-bygatedfull | Pass | 0.38125 | **全填探针 ⇒ Σy = 1830 槽 = 24.4/查询（零近似）** |
| 06:35:22 | v148-pyslice | Pass | 0.20 | py 切片窗 ⇒ 否 |
| 07:05:41 | v150-fp16arith | Pass 44.288 µs | 0.30 | fp16 逐步舍入 ⇒ 否；**并证明用例 2 是 fp16、golden 用 fp32 累加** |
| 07:36:00 | v151-closedby | Pass | 0.16875 | 闭合窗 + `by>1` 门控 ⇒ 把用例 2 打到 0.17（同形式 v22/v125 是 0.57/0.48） |
| 08:06:19 | v134-closedlocal | Pass | 0.4375 | 闭合窗 + 批内剔除；但 `seg` 绑在 `ign` 上 ⇒ `ign=0` 时退化成全量窗 |

**结论一句话**：16 炮里唯一 Pass 的是用例 1（v115，36.637 µs），用例 2 最高 0.70；
`precision` 只有 1.0 算过，所以用例 3–8 一次都没被执行过。
"""
if "本夜 16 炮的读数索引" not in s:
    s = s.rstrip("\n") + "\n" + ADD
    io.open(P, "w", encoding="utf-8", newline="\n").write(s)
    print("SHOTS.md appended ->", len(s.splitlines()), "lines")
else:
    print("already there")
