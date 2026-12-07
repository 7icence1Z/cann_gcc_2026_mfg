# v2267-c4-batchgm：方案 C 的数学/UB 闭环核实（3 条硬结论 + 可落地规格）

底座 = `ops/radius/v2265-c5-postS-ign/`。`DD==2`、`as = 256` 固定、`nb = 16`、`w = 4 096`。

## 结论 0（好消息）：**不需要 tile 化 `ppx/ppy`**，距离段原样保留

`dd` 本来就是 `w = 4 096` 宽的 `pcap` 平面；只要 `as = 256`，现有 32 条 `Adds` 写的正是
`dd[t*256 + i]` —— **与 tile-major 的几何逐位相同**。所以方案 C **只批化"掩码 + 压实 + ignSame"三段**，
距离段一行不动。这同时**省掉 `ppx_tiled/ppy_tiled` 两张 16 KB**（那两张在死区里放不下）。

## 结论 1（UB 闭环 ✅）：只需要 1 张 16 KB 表，`ppz` 死区正好装下

| 新结构 | 大小 | 落址 | 说明 |
|---|---|---|---|
| `ppjT`（`ppj_tiled[t*256+i] = ppj[i]`） | **16 384 B** | `ppz`（78 848…95 232，D=2 全死） | 每格建一次（16 条 UB 内 `Adds` 复制，或 16 条 `DataCopyPad`） |
| `msk` | 512 B | 原位 144 384 | **`mskB = 512` 注释原文就是"`w ≤ pcap ≤ 4096` lane ⇒ 512 B"** ⇒ 作者早已为 4 096 lane 预留 ✓ |
| 其余 | 0 | — | `hits` 16 384 装整批（`total_hits ≤ 16×256 = 4 096` ⇒ `hits` 最大 4 096 项 = 16 384 B **正好** ✓） |

**零越界**：`ppjT` 16 384 = `ppz` 恰好；`hits` 最大 4 096 int32 = `hits` 平面恰好；`msk` 4 096 bit = 512 B 恰好。
三项都是**恰好装满**，所以 `static_assert` 要把 `<=` 写成等号，越界会编译期炸，而不是真机 `ACL 507035`。

## 结论 2（API 闭环 ✅，但有 1 个必须先确认的 API 细节）

```cpp
// ① 1 条 CompareScalar 出 512 B 掩码（LSB-first，逐 256 lane 一组，天然 32 B 对齐）
CompareScalar(u.msk, u.dd, r2, CMPMODE::LE, 4096);          // 4096 lane ⇒ 512 B

// ② 1 条 GatherMask，16 个 repeat、每 repeat 32 B 掩码、源步 256 项
GatherMaskParams gp{ (uint8_t)0, (uint8_t)16, (uint8_t)0, (uint8_t)1 };
GatherMask(u.hits, u.ppjT, /*pattern*/0, true, u.msk, gp, totalHits);  // totalHits = rsvdCnt
```
- **repeat 语义**：`GatherMaskParams{src0BlockStride, repeatTimes, src0RepeatStride, src1RepeatStride}`，
  `repeatTimes = 16`、`src1RepeatStride = 1`（掩码按 32 B 前进）、`src0RepeatStride = 1`（源按 256 项前进）
  ⇒ 第 `t` 个 repeat 读 `dd[t*256..]` 的 256 个掩码位、压 `ppjT[t*256..]` 的 256 项 ✓
  **保序**：repeat 内按 lane 升序、repeat 间按 `t` 升序 ⇒ `hits` 天然 `t` 分块、块内 `j` 升序 = **扫描序** ✓
- ⚠️ **必须先在本机 shim 里确认 `GatherMask` 的 `repeatTimes>1` 形态被实现**（现有代码全是 `repeatTimes=1`）。
  若 shim 不支持，只能 N 次调用 —— 那就退回"每查询 1 条"，本方案收益归零。**这是唯一的技术前提。**

## 结论 3（🔴 两个必须承认的残项：150 µs 到不了，实测口径 ≈ 362 µs）

### (a) `off[t]` 32 B 对齐 ⇒ **逐查询 `Cast` 必须保留**，`Cast` 合批拿不到
`DataCopyPad` 的 **UB 源基址必须 32 B 对齐**；`off[t]*8 % 32 != 0` 一般成立 ⇒ 不能直接把
`hits64[off[t]..]` 写 GM。而 `Cast`（向量 op）**没有 32 B 对齐要求** ⇒ 唯一安全做法是
**每查询 1 条 `Cast(row64, hits[off[t]], CAST_NONE, kk8)` + 1 条 `DataCopyPad`**（与今天逐位相同）。
⇒ **16 条 `Cast` 省不掉**（你方案里的第 4 条在 UB 对齐上是不可行的，除非先做 1 次 UB→UB 重排，
而 UB→UB `Copy` 同样要求 32 B 对齐 ⇒ 循环论证）。

### (b) `cnt[t] < k` 的行必须逐行补 `(-1,-1)` ⇒ 行装配省不掉
与今天一致。⇒ 压实省得掉，**写回省不掉**。

### 逐段重算（诚实口径）

| S5 子阶段 | 现状 | 新 | 省 |
|---|---|---|---|
| 距离 32 `Adds` + 2 `Mul` + 1 `Add` | 204 | **204（不动）** | 0 |
| `CompareScalar` 16 条(248) | 82 | **27**（1 条 4 096 宽） | −55 |
| `GatherMask` 16 条 | 65 | **14**（1 条 16-repeat） | −51 |
| `ignSame` 6-op 向量链（L5200） | **40** | **≈0**（1 次标量位清零 × 16） | −40 |
| `Cast` + 行装配 + 写回 | 132 | 132 | 0 |
| 标量回读（`GetValue` 4.56/q） | 33 | 30（64 次/批） | −3 |
| 屏障/flag | 3 | 3 | 0 |
| **合计** | **≈ 520** | **≈ 374** | **−146（−28%）** |

⇒ **c4 414 → ≈ 362 µs（均分 +0.13）**。**150 µs 不可达**，缺口在 `Cast`+写回那 132 cyc/q（结论 3a/3b），
它需要"输出装配换形态"（每行 64 槽在 UB 里预铺 `(-1,-1)`、批 `Cast`、整批 `DataCopyPad` 一次写出
m×k 连续块）——**那是另一条线，且要改输出契约的写回粒度，风险独立**。

## 实现清单（若拍板做 −146 版）

1. `RadiusCsrUB<2>` 追加 `static constexpr int ppjT = oPZ;`（复用死区）+ `static_assert(ppjT + pcap * 4 == oPJ)`。
2. S5 池装载后，按格建 `ppjT`：`for (t=0;t<nb;t++) Adds(ppjT[t*256], u.ppj, 0, 256)`（16 条/格，摊 24 q ⇒ 55 cyc/q）
   —— **比 16 条 `Adds` 距离还便宜**，或者用 16 条 `DataCopyPad`（GM 源同址，异步）。
3. `ignSame` → 标量位清：对每条查询在 `ppj[0..al)` 二分找 `qi`（UB 标量读 ~7.4），命中则
   `msk[t*4 + (idx>>3)] &= ~(1 << (idx&7))`（`LocalTensor<uint8_t>::SetValue`）。
   ⚠️ 若 `al > 256`（1.1% 格）或 `nb*as > qn` 尾批 → **走旧路**（回退开关打印计数）。
4. 收 `totalHits = rsvdCnt`，逐查询 `off[t] = Σ_{t'<t} cnt[t']`（`cnt` 由 64 次 `uint64` 掩码 `GetValue` +
   `popcountll` 得到；也可直接读 `hits` 分块边界）。`kk8`、`k`、`(-1,-1)` 填充、first-K 全部沿用现状。
5. 门禁：`34/34` + `p8-c4-n24k-m25600` `ignSame=0/1`（打印"批路格数 / 回退格数 / totalHits 校验"）
   + `p8-c5-n57k-m5120-f16` `ignSame=0/1`（`poolG` 仍 0）。

**预登记判据**：c4 ≤ 375 µs ⇒ 兑现（−146 的 ±10%）；> 395 µs ⇒ 机制未生效（多半 `repeatTimes` 未生效）；任何 WA/RE ⇒ 退役。
