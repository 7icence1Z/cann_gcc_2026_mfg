# v2575-csrbulk 前置核查：目标变量**不存在**，不造包

- 结论时间：2026-12-05
- 角色：`csrbulk`（lead 的子代理）
- 结论：**`RadiusGlobalCSR` 里没有"逐查询 `y` GM 标量读"可换。**
  `a.y` 在该函数体内只有两处取值（L4739 / L5027），两处都已经是"每 512 查询一次
  `DataCopy` 批载 + ≤7/≤15 条标量尾"，即 `v2571` 想搬过来的东西**在 CSR 臂里本来就在**。
  ⇒ 按 lead 指示第 5 条，**不建 `ops/radius/v2575-csrbulk/`，不跑三闸，不发炮**。

> 说明：本文件只写 `build/csrbulk/`，未触碰任何既有包；未做任何 git 写操作。

---

## 1. 父包身份（只读）

| 文件 | 字节 | md5 |
|---|---|---|
| `ops/radius/v2571-yub/op_host/radius.cpp` | 23 620 | `b1388428c26c362b432e9d82a2a81a3f` |
| `ops/radius/v2571-yub/op_kernel/radius.cpp` | 366 099 | `c362617b95b74b3378008a3432fb4f86` |
| `ops/radius/v2571-yub/op_kernel/radius_tiling.h` | 1 562 | `1036a15004028cf2b3069319c56a7618` |
| `ops/radius/v2571-yub/op_kernel/tiling_key_radius.h` | 3 430 | `afada4ae46bf3485043760dd0bd40bde` |
| **四文件合计** | **394 711** | 上限 399 360，余 4 649 |

（另有 `NOTES.md` 19 007 B，不占上传四文件名额。）

---

## 2. 任务要求先读的三段：`v2571` 的 y 批载本体

`op_kernel/radius.cpp:994-1036`（只读）：

```cpp
const int64_t yLen  = nq * DD;
const int64_t yGran = FP16 ? 16 : 8;
const int64_t y0    = qbase * DD;
const int64_t ybase = y0 & ~(yGran - 1);
const int64_t yoff  = y0 - ybase;
const int64_t yfin  = ((yoff + yLen + yGran - 1) / yGran) * yGran;
const bool ybulk = (yfin <= (int64_t)(QM * DD + 16)) && (ybase + yfin <= a.m * DD);
if (ybulk) {
    if (FP16) {
        DataCopy(qybh, gyh[(uint32_t)ybase], (uint32_t)yfin);
        SetFlag<HardEvent::MTE2_V>(0);
        WaitFlag<HardEvent::MTE2_V>(0);
        Cast(qyb, qybh, RoundMode::CAST_NONE, (int32_t)yfin);
    } else {
        DataCopy(qyb, gy[(uint32_t)ybase], (uint32_t)yfin);
        SetFlag<HardEvent::MTE2_V>(0);
        WaitFlag<HardEvent::MTE2_V>(0);
    }
    PipeBarrier<PIPE_ALL>();
}
```

`radius.cpp:1123-1130` 的消费端：`yy0/yy1/yy2` 走 `ybulk ? qyb.GetValue(...) : qyN.GetValue(q)`。

---

## 3. `RadiusGlobalCSR` 内 `a.y` 的**全部**取值点（逐行）

函数边界：`radius.cpp:4376` 起，`radius.cpp:5939` 的 `return true;` 收尾；中间无第二个 `__aicore__` 定义。
把 `a.y` / `gQY` / `pQY` / `RadiusLoadPoint` 四种形态全部枚举（`Select-String` 限定 4376..5945）：

| 行 | 表达式 | 形态 | 是否逐查询 GM 读 |
|---|---|---|---|
| 4581 | `__gm__ float *pQY = reinterpret_cast<...>((qyInO1 ? b1 : b0) + qyOff);` | 输出查询平面指针 | 否，基址 |
| 4739 | `RadiusCsrLoadPts<DD, FP16>(u.raw, u.halves, a.y, st, len);` | **每 512 查询一次 DataCopy 批载** | 否（贡献 ≤7/≤15 条尾） |
| 5027 | `RadiusCsrLoadPts<DD, FP16>(u.raw, u.halves, a.y, st, len);` | 同上（阶段 4 再载一次） | 否（同上） |
| 5051 | `pQY[(uint32_t)dst] = vy;` | **写**输出平面 | 否 |
| 5317 | `DataCopyPad(u.qcb[qblk], gQY[qbase], ...);` | 输出平面 → UB（每 128 查询一块） | 否，已是 DMA |
| 5659 | 同上 | 同上 | 否 |
| 5701 | 同上 | 同上 | 否 |
| 5719 | `RadiusLoadPoint<DD, FP16>(a.x, j, v0, v1, v2);` | **点**（`a.x`）逐点标量读 | 否，读的是 x |

- 全文没有 `a.y[...]`、没有 `gy[...]`、没有 `reinterpret_cast<__gm__ ... *>(a.y) + ...` 的逐查询下标。
- 阶段 5/6 的 `qy` 全部来自 `u.qcb.GetValue(qblk + q)`（UB 标量读，`radius.cpp:5664/5709`），
  其数据来自 L5317/5659/5701 的 `DataCopyPad`，**不是** `a.y` 的 GM 标量读。
- 阶段 1 的 bbox 只碰 `a.x`；阶段 6 的 `RadiusLoadPoint(a.x, ...)` 也只碰 `a.x`。

---

## 4. `RadiusCsrLoadPts` 本身就是"按 chunk 批载"（`radius.cpp:4095-4124`）

```cpp
const int32_t unit = FP16 ? 16 : 8;
const int32_t bulk = len & ~(unit - 1);
// 前半：DataCopy(..., gm[(uint32_t)(st * DD)], (uint32_t)(bulk * DD));
//        FP16 时再 Cast 回 fp32，PipeBarrier<PIPE_ALL>()
// 后半：for (int32_t t = bulk; t < len; ++t) { RadiusLoadPoint<DD, FP16>(base, st + t, ...); }
```

即：`unit = 16/8`、`bulk = len & ~(unit-1)`、`DataCopy` 的起点是 `st*DD`（块基址，天然 32 B 对齐）、
只对 `len % unit` 条尾做逐查询 `RadiusLoadPoint`。
**结构与 `v2571` 的 `ybulk` 块逐条同构**（`yGran`/`yfin`/`DataCopy`/`Cast`/尾标量），
差别只是 CSR 把 (x,y[,z]) 交错一起载（因为阶段 2/4 都要全分量），且 chunk 宽 `pblk = 512`，
与 `RadiusGridScan` 的 `QM = 512` 恰好同宽。

---

## 5. 逐格量化：c4/c5 实际还剩多少"逐查询 y 标量读"

`pblk = 512`（`radius.cpp:3802`），c4/c5 每核查询数都 < 512 ⇒ **每阶段只有 1 个 chunk**，尾长 = `nq % unit`。

| 格 | DD | FP16 | 每核 `nq` | unit | bulk | 尾/阶段 | 阶段数 | 每核 y 标量读 | @73 cycle | 占该格 |
|---|---|---|---|---|---|---|---|---|---|---|
| c4 | 2 | 否 | 189 或 190 | 8 | 184 | 5 或 6 | 2 | 20 ~ 24 次 | 1 460 ~ 1 752 cycle | ≈1.0 ~ 1.3 µs / 416.7 µs = **0.25 ~ 0.31 %** |
| c5 | 3 | 是 | 127 或 128 | 16 | 112 或 128 | 15 或 0 | 2 | 0 ~ 90 次 | 0 ~ 6 570 cycle | **0 ~ 2.4 %**（仅 127 那半核） |

- 这不是"每查询 3 次"：CSR 每查询的 y 已经由 `DataCopy` 覆盖，标量只兜 `len % unit` 条尾。
- 若硬按 lead 的算法（219 cycle × 189 = 30 µs，3 × 189 = 567 次 GM 标量读），
  实际只有 **20 ~ 24 次**（c4）⇒ 账被高估 **≈24 ~ 28 倍**；c5 实际 0 ~ 90 次 ⇒ 20 µs 无依据。
- 换句话说：`v2571` 在 `RadiusGridScan` 里做的"批载"，CSR 臂**从 `v2043` 起就有**，
  本任务等于"把已经存在的机制再写一遍"。

### 5.1 就算按 lead 自己的 30/20 µs 兑现，也过不了发炮线

用 lead 给的 `tbest = [5.130, 4.450, 30.554, 77.606, 58.199, 30.931, 5.197, 4.507]`，
`score = 100 / (1 + ln(t / tbest) / ln 1.5)`，`ln 1.5 = 0.405465`：

| 步 | c4 | c5 |
|---|---|---|
| ① 由 30/7.2 %、20/10.2 % 反推父包 `t` | 416.67 µs | 196.08 µs |
| ② 现值 `ratio = t/tbest` | 5.3694 | 3.3695 |
| ③ `ln(ratio) / 0.405465` | 4.1451 | 2.9960 |
| ④ `100 / (1 + 上格)` | **19.44** | **25.03** |
| ⑤ 兑现后（386.67 / 176.08） | **20.16** | **26.81** |
| ⑥ 单格 Δ | +0.72 | +1.78 |
| ⑦ **均分 Δ = (0.72 + 1.78) / 8** | **+0.31** | 同左 |

**+0.31 < +0.5**（AGENTS §0.6 发炮判据）⇒ 即使机制真存在，也不该发。
若改用 AGENTS §0.0 里唯一的真机 c4/c5 读数（757.915 / 367.914 µs），四步结果更小：
c4 +0.23、c5 +0.46 ⇒ 均分 **+0.09**。

---

## 6. UB 预算（父包实数；"新包"列不适用，因为未造包）

`RadiusCsrUB<DD>`（`radius.cpp:3789-3841`）：

| 格 | DD | FP16 | 父 `ubEnd` | 父 `ubEndR` | 假想 `+qyb` | 假想 `+qybh` | 假想末值 | 192 512 线 |
|---|---|---|---|---|---|---|---|---|
| c4 | 2 | 否 | 188 928 | **190 976** | +4 160 | — | 195 136 | **越线 2 624** |
| c3 | 2 | 是 | 188 928 | 190 976 | +4 160 | +2 080 | 197 216 | **越线 4 704** |
| c5 | 3 | 是 | **191 520** | 191 520 | +6 208 | +3 104 | 200 832 | **越线 8 320** |
| c6 kW | 2 | 否 | 188 928 | 190 976 | +4 160 | — | 195 136 | **越线 2 624** |

- 结论：**追加不可行**，必须像 `ppz` 那样别名死窗口；这本来要写一整张生命周期证明。
- `oW0`（`radius.cpp:853`）只存在于 `RadiusGridScan`，**不在 `RadiusCsrUB` 里**；
  本任务不碰 `RadiusGridScan` ⇒ **`oW0` 不移动**（未造包，也无需讨论）。
- `workspace_bytes = 0` 不变（host 未动）。

---

## 7. 路由复核（顺带纠正一处行号）

- kernel：`radius.cpp:6050-6068` 的 `if constexpr (!SMALL_US && USE_CSR)` 先试
  `RadiusGlobalCSR<...>`，返回 `true` 就 `return` ⇒ c4/c5 根本到不了 `RadiusRunRange`。
- host：`op_host/radius.cpp:104-113` 的 `csr_shaped` 在判题机 `num_cores_aiv == 40` 下对 c4/c5 置
  `USE_CSR = 1`；`SMALL_US` 由 L64-65 的 `wide_axis` 置 0。
- **纠正**：任务里说 `if constexpr (!SMALL_US && (!USE_CSR || (!FP16 && DD == 2)))`（L3684）是
  "进 `RadiusGridScan` 的门"——**不准确**。L3684 的门包住的是 L3685 的 `RadiusUbDirect`；
  `RadiusGridScan` 的调用在 L3695/L3704，没有这层 `if constexpr`。
  c4/c5 不进 `RadiusGridScan` 的真正原因是 L6050 的路由顺序（CSR 先跑且返回 true），不是 L3684。
  这不改变结论，但下一包若按 L3684 推理会走错方向。

---

## 8. 四档预登记（**未启用**，只为证明阈值也过不去）

| 档 | 判据 |
|---|---|
| 成 | `c4 ≤ 386.7 ∧ c5 ≤ 176.1`（各吃满 30/20 µs）⇒ 预期均分 **+0.31**，仍低于 +0.5 |
| 半成 | `c4 ∈ (386.7, 401.7] ∧ c5 ∈ (176.1, 186.1]` ⇒ +0.16 |
| 关线 | `abs(Δc4) ≤ 1.5 % ∧ abs(Δc5) ≤ 1.5 %`（410.4~423.0 / 193.2~199.0）⇒ 判「y 读已被既有批载隐藏」，219 cycle 账作废 |
| 回滚 | `c4 > 423.0 ∨ c5 > 199.0`，或任何 WA/RE，或 `precision < 1`，或任何未碰格变差 > 2 % |

窗口计：`c2`（与 c1 一起读）。**四档均未启用**——机制不存在，没有包可登记。

---

## 9. 合规与自检

- **未造包**：`ops/radius/v2575-csrbulk/` 未创建；既有包一个字节未改（父包四文件 md5 见 §1）。
- **未跑三闸**：`run_suite.py` / `harness_uslean32.py` / `run_us4verify.py` 都以包名为入参，
  没有包时跑出来的不是本包的读数，贴了反而误导。
- **未发炮**：没有 `fire_pkg.py`、没有 `cannjudge.py submit`。
- **无 git 写**：没有 add/commit/push/merge/rebase/stash/checkout。
- 写盘只落在 `build/csrbulk/EVIDENCE.md`。
- 文本体检（写入后执行）：CRLF = 0、裸 CR = 0、U+FFFD = 0、控制字符 = 0、花括号 `{` 数 == `}` 数。

## 10. 如果仍想动 CSR 的 y（不建议）

唯一还剩的真空隙是 §5 的 `len % unit` 尾（c4 约 20~24 次标量读、c5 约 0~90 次），
把它并进 `DataCopy` 需要新护栏（`ybase + roundup(len) <= a.m*DD`）并别名 UB，
预期均分 **≤ +0.05**（按 §5.1 同一台秤），远低于 +0.5 ⇒ 不值得占一发。
