# v2657q2x 设计稿（2-in-flight QVec）— 交接给下一个会话

> 未实现。原因：写这个包需要重排 `RadiusCubQVec` 整段内层（UB 临时区、压实分界、行写 pairing），
> 本次会话上下文已不足以安全落地；**半成品有崩溃风险**（参照 `v2650one`）。下面是可直接执行的完整设计。

## 依据（`v2648wb` 实测，同窗口）

| 格 | 建表后机身 | 每查询 | alx | 8 级串行链占比 |
|---|---|---|---|---|
| c6 | 77 µs (85 条/核) | 0.91 µs = 1450 cycle | 128 | ~1/2 |
| c4 | 49 µs (42.7 条/核) | 1.15 µs = 1830 cycle | 512 | ~3/4 |
| c3 | 21.5 µs (7.2 条/核) | 3.0 µs = 4800 cycle | 320 | ~4/5 |

按带宽这些算术只该 `8 op × alx × 0.156`：c6 160 / c4 640 / c3 400 cycle ⇒ 实测是 **9×/2.9×/12×**。
差的全是 **8~9 道 `PIPE_V` 的流水清空（每道 ~50 cycle）+ `GatherMask` 长延迟 + `rsv` V→S**。

## 目标

把 **两条查询** 放进同一段屏障区间：每道屏障仍然只清一次流水，但服务 2 条查询 ⇒ 延迟成本半化。
**不动算术 lane 总量**（那是带宽，已经很便宜），只砍屏障/延迟次数。

## 改动清单（唯一变量 = 内层 pairing）

1. **表复制（一次性，不改语义）**：`xh0/xh1/xhj` 各再存一份到 `[al..2al)`，即建表时把每个
   `Adds(u.xh0[nx], ...)` 改成两处写（`nx` 与 `nx+RADIUS_CUB_HALF`）。表上限 `alx ≤ 2048`（c4 512、c3 320、c6 128 全部满足）；
   `RADIUS_CUB_HALF` 取 2048，检查 UB：三平面各 2×2048×4 B = 16 KB（原 16 KB/平面 → 需 32 KB/平面）
   ⇒ **必须先核 `RadiusCubUB` 布局**（现 `xh0 0 / xh1 16K / xhj 32K`，各 16 KB）：
   若放不下，退而 **只复制 xh0/xh1**、`xhj` 单独一次 gather 取回（A/B 两段各一次），成本多 1 op。

2. **两查询配对**：外层 `for (t = 0; t + 1 < qn; t += 2)` 取 `(q0a,q1a,qja)`、`(q0b,q1b,qjb)`；
   `bmax` 已是偶数对齐时无需改行写（`RadiusCubRowStage` 按 slot 独立，slot=0/1 天然支持一对）。

3. **内层**（A 段 `[0,H)`、B 段 `[H,2H)`，H = alx 向上取 64 对齐）：
   ```
   Adds(t1,      xh0, -q0a, H);      Adds(t1[H],      xh0[H],      -q0b, H);
   Adds(t2,      xh1, -q1a, H);      Adds(t2[H],      xh1[H],      -q1b, H);
   PipeBarrier<PIPE_V>();            // 1 道服务 4 条 op / 2 条查询
   Mul(t1, t1, t1, 2H);              Mul(t2, t2, t2, 2H);
   PipeBarrier<PIPE_V>();
   Add(t1, t1, t2, 2H);
   PipeBarrier<PIPE_V>();
   CompareScalar(msk, t1, r2, LE, 2H);   // ⚠️ 2H 必须 64 对齐，否则破坏 64-bit 掩码字（硬规则）
   PipeBarrier<PIPE_V>();
   GatherMask(gf, xhj, msk, true, 2H, {1,1,0,0}, rsv);   // 一次压实拿到两查询命中，A 在前 B 在后
   ```
   **分界点**：再跑一次只覆盖 A 段的 `CompareScalar`+`GatherMask`（`H` 段）拿 `rsvA`
   （或用 `GatherMask` 的 pattern 只取低 `H/64` 个掩码字）；则 `gotA = min(rsvA,kk)`、`gotB = min(rsv−rsvA,kk)`。
   ⚠️ B 段起点是 `rsvA`，B 段要拷到 `u.hi` 时用 `Adds(u.hi, u.gf[rsvA], 0, g8b)`。

4. **仍必须保留**：`Duplicate(u.hi,-1,kk)`、`Duplicate(u.gf,-1,...)` 每查询一次（kk lane，便宜但占屏障，
   可提到配对循环外做 2 份）；`Cast(u.hi ← u.gf)` 每查询一次（这条无法合并，因为 `hi` 只有 256 槽）。

5. **奇尾**：`qn` 为奇数时最后一条走**原单查询路径**（保留 `RadiusCubQVec` 不删）。

## 预登记判据（同窗口 A/B，三格各 3 次）

- c6 `< 104.6 × 0.94 = 98.3 µs`（−6%）、c4 `< 95.4 µs`（−6%）、c3 `< 51.5 µs`（−9%）才算兑现；
- **8 格 `mismatches=0`**（c1/c3/c4/c4d/c5/c6/c6d/c8）+ `_suite_vec` 29/29；
- 反证：若 c3 收益 <3% 而 c6 >8% ⇒ 说明降压主要在"每核查询多"的格，c3 的 4800 cycle 另有原因（回去查 `RadiusCubRowStage`）。

## ⭐ 落地建议：**不要复制表**，用第二组临时区（更简单、不动 UB 布局）

`nx` 是**窗口内点数**（实测 c6 171 / c3 341 / c4 427 ⇒ `alx` 128/320/512），远小于平面宽 4096 ⇒ 空间本来就够，
但"复制表"要在建表循环里多写一遍三平面（+3 op/块），**不如直接开第二组临时区**：

```
Adds(t1,  xh0, -q0a, H);   Adds(t2,  xh0, -q0b, H);   // 独立，可背靠背
Adds(rmf, xh1, -q1a, H);   Adds(p0,  xh1, -q1b, H);   // 用建表后已空闲的 rmf/p0
PipeBarrier<PIPE_V>();                                 // 1 道管 4 条 op / 2 查询
Mul(t1,t1,t1,H); Mul(t2,t2,t2,H); Mul(rmf,rmf,rmf,H); Mul(p0,p0,p0,H);
PipeBarrier<PIPE_V>();
Add(t1,t1,rmf,H); Add(t2,t2,p0,H);
PipeBarrier<PIPE_V>();
CompareScalar(msk,   t1, r2, LE, H);   CompareScalar(msk[H/64], t2, r2, LE, H);   // 掩码拼成一条 2H
PipeBarrier<PIPE_V>();
GatherMask(...)   // 2H，A 在前 B 在后
```
临时区：`t1/t2`（4096 float）＋ `rmf/p0`（建表后空闲）——**四个都在现有布局内，零新增 UB**。
`msk` 是 176K 起的 512 B 区（`RADIUS_CUB_W/8`）⇒ 2H/64 ≤ 128 字 ✓（H=512 时 2H/64=16）。

## 风险

- `2H > 4096` 时（若 `alx > 2048`，当前无格触发）必须回退单查询路径。
- `CompareScalar` 写整 64-bit 掩码字 ⇒ `2H` 必须 64 对齐（c3 320×2=640 ✓、c4 1024 ✓、c6 256 ✓）。
- 一次 `GatherMask` 拿两查询命中会让 **B 段的命中挤在 A 段之后**，若 B 段命中数 > `kk` 需截断（first-K 语义对每条查询独立
  ⇒ 截断到 `kk` 是正确语义，因为每条查询自己的前 K 个命中都在自己那一段内、且段内保持 j 升序）。
