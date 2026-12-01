# v1763-us4-vecrow —— µs 四格（c1/c7/c8/c2-b0）单块零除法零标量整行向量落盘

**状态：`sid：未发`。基于纯净新底座 `v1760-base-10x8`（34.03 + 10×8 网格），直击 µs 四格机身的 659 cycle/q 逐命中标量取出与 `/ 12` 整数除法。**

## 1. 血统与排重
- 父包：`ops/radius/v1760-base-10x8`；`op_host`/`tiling_h`/`tiling_key_h` 与 `v940-c2vec` 逐字节相同。
- 排重确认：双表（`shotlog.tsv` + `shots_pending.tsv`）核查，`v1231`/`v1603` 均从未发过；且本包不加 `!a.seg` 门、直接做整行 `wr8` 向量 `Cast(int64←int32)` 写进已预填 `-1` 的 `sk.u0/sk.u1`（c1/c7/c8 100% 覆盖），0 新增 UB（复用 `oIX` 死槽与 `oTT+256`）。

## 2. 机制
- 单块小 shape（`n <= NB && !segGate && bs && sk.burst && nbase == 0 && valid == n && cntq == 0 && kk <= 64 && (kk & 7) == 0`）：
  1. 在 `oIX` 死槽用 6 条 `Adds<int32_t>` 倍增造 `0..ntab-1` 恒等表（已由 `v719` 8/8 Pass 证实）；
  2. `GatherMask(sel, ixi, ...)` 直接压实出 `int32` 全局下标（0 除法）；
  3. `Duplicate(qbuf, qi, wr8)` + 夹缝 `[wr, wr8)` 补 `-1` + 2 条 `Cast(sk.u0/u1[q*kk], ..., wr8)`（严格 32 B/64 B 对齐，已由 `v809`/`v1720` 8/8 Pass 证实）整行写入 burst UB 缓冲，彻底跳过 32 次逐命中标量取出与 `/ (DD*4)` 除法。

## 3. `[UNVERIFIED]` 预期收益与预登记判据
- 预期 `[UNVERIFIED]`：c1/c7/c8 每查询机身从 ~947 cycle 降到 ~300–400 cycle（省 `~0.8–1.2 µs`），c1 `8.56 → ~7.4–7.8 µs`、c7 `8.92 → ~7.7–8.1 µs`、c8 `7.33 → ~6.5–6.8 µs` ⇒ **预期均分 `+1.5 ~ +3.0`（总分冲向 `35.5–37.0+`）**；机身轻了之后，下一轮即可把 `B` 从 20 下压冲刺 `tbest`！
- 预登记判据：8/8 Pass 且 c1 `< 8.1 µs` ∧ c7 `< 8.4 µs` 为兑现。
