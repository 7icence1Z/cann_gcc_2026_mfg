# -*- coding: utf-8 -*-
"""把 v835 的判决写进 FACTS §12.8.2（追加 12.8.3 判决块）。"""
import pathlib

BLOCK = """
### 12.8.3 ★★★ 判决（`v835-probe-nostore`，sid `6b05b44085ad43bbe046cee0`，2026-11-24 23:58）：**写回 ≈ 2%，DECOMP 口径整条作废**

只删 `RadiusCellExact` 里两行标量 GM 存（`a.o0[i*a.k+count]=i;` / `a.o1[i*a.k+count]=id;`），
标量读、`id<0`/`ignSame` 过滤、`++count`、`counts`、返回值**一字不动**：

| 用例 | 本发 µs | 同窗口 v810 | 差 |
|---|---|---|---|
| c1 | 9.083 | 9.273 | −2.0%（窗口） |
| c2 | 7.433 | 7.603 | −2.2%（窗口） |
| c3 | 70.221 | 72.171 | −2.7%（窗口） |
| **c4** | **641.510** | **659.090** | **−2.7%（≈窗口）** |

- precision `0.919325 ≠ 1` ⇒ 这两行**确实被执行过**（不像 `v819` 那种删到冷分支的空读数）。
- 本发 c1/c2/c3 整体快 2.0~2.7% ⇒ 这一发的窗口本身偏快 ⇒ **写回段的净价 ≈ 0~1%**。

**结论（今后按此执行）**
1. **`DECOMP_1124.md` 的「建候选 26% / 精确复核 18% / 标量写回 56%」在判题机上整条作废**，
   别再拿它做设计输入（它是千域云 910B2、40 reps、48 AIV 的局部口径）。
2. 写回段（标量 GM 存 / UB 镜像 / `DataCopyPad` / 预填）**永久关闭**，六发读数为证：
   `v378`/`v604`/`v606`/`v649`/`v650`/`v814`/`v817`/**`v835`**。
3. ⇒ **c4 的 ~640 µs 在「`RadiusCellExact` 每行结构开销 + 查询→格分类 + 建候选」里**，
   三者按我 12.9 的模型给的是 **≈91% / ≈5% / ≈4%**（写回按 0 计，与实测一致）。
   **主攻方向 = 每行结构开销**，具体三刀：① 删"干跑校验"的 ~37 次 V→S 阻塞读（`nacc=min(nh,k)` 免费可得）；
   ② 行批（RB 行共享一份 `PIPE_V` 组与一次 `CompareScalar`）；③ `PIPE_ALL`→`SetFlag/WaitFlag<V_S>`。
4. **仪器纪律补一条**：探针的判据必须同时看 **precision**。`precision == 1` 说明你删的东西**没被执行**
   （`v819` 就是这样白花一发）；`precision ≠ 1` 才证明分支跑了。这一条应写进每支探针的 NOTES。
"""

p = pathlib.Path("FACTS.md")
s = p.read_text(encoding="utf-8")
if "12.8.3" in s:
    print("already")
else:
    anchor = "**在此之前，任何\"写回只值 2.3%\"\"写回 56%\"都只能标 `[UNVERIFIED]`。**\n"
    assert s.count(anchor) == 1, s.count(anchor)
    s = s.replace(anchor, anchor + BLOCK, 1)
    p.write_text(s, encoding="utf-8", newline="\n")
    print("ok", len(s))
