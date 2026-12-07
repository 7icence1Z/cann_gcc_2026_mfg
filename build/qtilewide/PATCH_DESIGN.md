# v2570-qtilewide —— 「y 批载」补丁设计（**未落地、未过闸门、不许直接发**）

> 本文件不是包，是给下一个臂的施工图。工单来源：`ops/radius/v2570-qtilewide/NOTES.md` §4/§7.2。
> 它**不是**被本炮否决的「64-lane 矩阵臂」，而是 `X` 表里唯一真能摊薄的一项（3 次 GM 标量 y 读 = 219 cycle = `X_fixed` 的 66 %）。
> 同一形态在 `v940` 血统上已经有成品：`ops/radius/v1593-ybulk`（六闸全绿、从未发炮）。本设计只是把它挪到 `v2564` 血统，
> 并补上那份实现没写的三条护栏（32 B 对齐 / 不越界 / 32 B 倍数 count）。

## 0. 硬前提（先算，再写代码）

- 父包 `v2564-nettabcap`，`workspace_bytes = 0` 不动，四文件 < 399 360 B（现余 7 282 B）。
- 只动 `RadiusGridScan<DD,FP16>`（L818）。**不动 c6 的路**（c6 走 `RadiusUbDirect`，从不进此函数）。
- 语义必须逐位等价：只换"y 从哪读"，不换"读到什么"。y 数组 `a.y` 是 `m × DD` 连续，查询 `q` 在 `(qbase+q)*DD`。

## 1. UB 账（独立重算，已与 `v1400` 的 `_ubcalc.py` 表逐字节吻合）

新增两槽：`oQYB = (QM*DD+16)` 个 float、`oQYBH = fp16 时 (QM*DD+16)` 个 half。

| 形状 | `ubEnd` 旧 → 新 | Δ | `wEnd` 新 | 距 192 512 B |
|---|---|---|---|---|
| `D=2 fp32 NB=2048` | 74 176 → 78 336 | +4 160 | 143 872 | 48 640 |
| `D=2 fp16 NB=2048` | 82 368 → 88 640 | +6 272 | 154 176 | 38 336 |
| `D=3 fp32 NB=2048`（c1） | 92 480 → 98 688 | **+6 208** | 164 224 | 28 288 |
| `D=3 fp16 NB=2048`（c7） | 104 768 → 114 112 | **+9 344** | 179 648 | **12 864** |
| `D=2 fp32 NB=512`（c6 档） | 24 832 → 28 992 | +4 160 | 94 528 | 97 984 |

全部 `wOK = true`（L854 判据）。最紧的 c7 仍留 12 864 B。复算脚本见本目录 `ub_budget.py`。

## 2. 三条护栏（缺一条就会在真机炸，本地 shim 全查不出）

1. **GM 起点 32 B 对齐**：`y0 = qbase*DD` 一般不是 8 的倍数（c1 `qbase=7, DD=3 ⇒ 21`）。
   故 `ybase = y0 & ~(gran-1)`（`gran = 16`（fp16）/`8`（fp32）），`yoff = y0-ybase`，读的时候加 `yoff`。
2. **不越界**：只读 `[ybase, ybase+yfin)`，要求 `ybase + yfin <= a.m*DD`，否则**整 chunk 回退**原标量路（不是部分回退）。
3. **count 是 32 B 的倍数**：`yfin = ceil((yoff + nq*DD)/gran)*gran`；`Cast` 的 count 也用 `yfin`（偶数对齐）。
   另外 `yfin <= QM*DD+16` 作为容量护栏。

## 3. 补丁（逐处，行号是父包行号）

**(1) L842-847 后**
```cpp
const uint32_t oQYB  = cur; cur = ((cur + (uint32_t)((QM * DD + 16) * 4) + 63u) & ~63u);
const uint32_t oQYBH = cur; cur = ((cur + (uint32_t)(FP16 ? ((QM * DD + 16) * 2) : 0) + 63u) & ~63u);
```

**(2) L877 后**
```cpp
LocalTensor<float> qyb (TPosition::VECCALC, oQYB,  (uint32_t)(QM * DD + 16));
LocalTensor<half>  qybh(TPosition::VECCALC, oQYBH, (uint32_t)(FP16 ? (QM * DD + 16) : 1));
```

**(3) L884 后**
```cpp
GlobalTensor<float> gy;  gy.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(a.y));
GlobalTensor<half>  gyh; gyh.SetGlobalBuffer(reinterpret_cast<__gm__ half *>(a.y));
```

**(4) 替换 L984-1000 的 y 预取头**（保留 `qct`/`qfl` 那三行）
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
        SetFlag<HardEvent::MTE2_V>(0); WaitFlag<HardEvent::MTE2_V>(0);
        Cast(qyb, qybh, RoundMode::CAST_NONE, (int32_t)yfin);
    } else {
        DataCopy(qyb, gy[(uint32_t)ybase], (uint32_t)yfin);
        SetFlag<HardEvent::MTE2_V>(0); WaitFlag<HardEvent::MTE2_V>(0);
    }
    PipeBarrier<PIPE_ALL>();      // MTE2/V(批载) → S(逐查询标量读)
}
```

**(5) 体内 L1089-1091 改成优先读批载槽**（省掉 `qy*` 那一跳：6 次 UB 标量访问/查询 ≈ 44 cycle）
```cpp
const float yy0 = ybulk ? qyb.GetValue((uint32_t)(yoff + q * DD + 0)) : qy0.GetValue((uint32_t)q);
const float yy1 = ybulk ? qyb.GetValue((uint32_t)(yoff + q * DD + 1)) : qy1.GetValue((uint32_t)q);
const float yy2 = (DD == 3) ? (ybulk ? qyb.GetValue((uint32_t)(yoff + q * DD + 2))
                                    : qy2.GetValue((uint32_t)q)) : 0.0f;
```
（L984-1000 里的 `qy0/qy1/qy2.SetValue` 保留在 `!ybulk` 分支即可；两路都写会白付 22 cycle，故用 `if (ybulk) … else …` 分开。）

## 4. 已知风险（发炮前逐条衡量）

| # | 风险 | 依据 | 缓解 |
|---|---|---|---|
| 1 | **`93 ns/查询` 这个 y 锚点是二手**（`FACTS.md` §63.7，`cap=20` 机身） | 按它记账得 `+1.49~+2.74` 均分，对一个从没发过的机制**不可信** | 先发"y 代价复算"探针，或直接把本臂当探针（预登记"观察"线 `\|Δc1\| ≤ 1.5 %`） |
| 2 | `DataCopy` 的 GM 起点/长度对齐全靠 §2 三条护栏 | 本仓真机炸过 `ACL 507035`（32 B 写粒度）；本地 shim 没有对齐规则 | 三条护栏 + 整 chunk 回退，不回退到"部分加载" |
| 3 | `Cast` 的 count 非 64 倍数 | 本仓所有现存的 `Cast` 都用 `al*DD`（64 的倍数） | `yfin` 按 `gran` 取整后是 8 的倍数（fp32）/16 的倍数（fp16）⇒ 32 B 的倍数 |
| 4 | `qy2` 在 `DD==2` 时只 1 个元素 | L875 `(DD == 3 ? QM : 1)` | §3(5) 用 `(DD == 3) ? … : 0.0f` 短路，不读 |
| 5 | `a.m` 是全局 `m`，`y` 也是全局基址 | L986 逐字 `+ (qbase+q)*DD` | 若某调用点传的是偏移后的 `a.y`，护栏 2 会误判 ⇒ 落地前把 `RadiusRunSegVecF32`/`RadiusRunRangeBlocked` 的实参逐个核一遍 |

## 5. 预登记（照抄主 NOTES §8，不要另立）

成功 c1 ≤ 5.90 / 半成 ≤ 6.45 / 观察 `|Δc1| ≤ 1.5 %` / 回滚 c1 > 6.79 或 c2 同向 > 1 %。
窗口计 = `c2`，c1 与 c2 必须一起读。只比 µs 四格。
