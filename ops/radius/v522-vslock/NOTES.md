# v522-vslock —— 每块每查询一次全排空

血统：`v511-f2cast`（纪录包，均分 **24.867**）。内核 md5 见 §5。

## 0. 本包之前先纠一条大错（今晚的读数是这么来的）

`RadiusRunRange` 的进臂路由是**先试稠密网格臂**：

```cpp
if (!FP16 && (!a.seg || a.bx == 1) && a.n >= 256) {
    if (RadiusBucketScan<DD>(...)) { return; }          // F2 桶索引
    if (a.n >= 256) { if (RadiusGridScan<DD,false>(...)) { return; } }
    RadiusVecGateScan<DD>(...);                          // ← 只有上面 return false 才走到
    return;
}
```

而 `RadiusGridScan` **只在 `ubEnd > 188 KB` 时 `return false`**（L1030；另一处 `return false` 在
`#if NRC_GM_PLANE` 的探针里，本仓不编）。实测 `ubEnd = 164608 B < 192512 B` ⇒ 它**恒返回 true**
⇒ **`RadiusVecGateScan` / `RadiusVecGateScanHalf` 对 c1–c8 是死代码。**

后果（必须写下来，否则会继续在死代码上烧炮）：

1. **v519 的两条"定律"作废**。它把"每块加一次 `PipeBarrier<PIPE_ALL>` ⇒ c7 +6.01 / c8 +5.47 µs"当作
   "这些臂是串行化受限"的证据——那两处改动**改在死代码上**，那 6/5 µs 是 ±3 µs 仪器噪声的尾部。
   同理它的"稠密 ms 格不是标量受限（删 2048×DD 次 GM 重读，c4 −0.39 µs）"也是**在死代码上删的**，
   该结论**撤回**：c4/c5/c6 对"每块标量活"的敏感度**至今没测过**。
2. **v521-pipe 撤发**：它挪的是 `RadiusVecGateScan`/`Half` 里的旗标 ⇒ 精确 no-op。
3. **v520 是真读数**（它改的是 `RadiusGridScan` 的造表段）⇒ 那一发的 Δ 仍然有效、仍然指向
   "每核固定标量活"是真的（c6 +34.92 µs）。

## 1. 唯一变量

`RadiusGridScan` 的内层循环（L1233–1286）里，`GatherMask` 写完 `sel` 后有一句：

```cpp
PipeBarrier<PIPE_ALL>();   // V(GatherMask) 写完 → 标量读 sel
```

它在 `for (nbase += NB)` × `for (q < nq)` 的**最里层** ⇒ 每核全排空次数 = **块数 × 查询块数 × 本块查询数**。
稠密格（c4/c5/c6）上一核的查询数是四位数、块数是个位数到十几 ⇒ 全排空次数是 **10^4~10^5 量级**。

改成只等这一条依赖：

```cpp
SetFlag<HardEvent::V_S>(0);
WaitFlag<HardEvent::V_S>(0);
```

## 2. 可证性（为什么不会丢依赖）

- 本行之后到下一轮 V 写之间，标量只做两件事：`sel.GetValue(r)`（读 GatherMask 的落点）、
  `qct.GetValue / SetValue`（读写的 `qct` 是**上一轮** V 写的，早被同一句屏障保过）。
- `RadiusPut2` 走 GM 标量写 / 攒批 `DataCopyPad`（MTE3），**不与 sel 有依赖**；老的 `PIPE_ALL` 顺带把它也排空，
  但排空它**不改变语义**（攒批有自己的 flush 点）。
- `SetFlag<HardEvent::V_S>` 在本文件已被 fp32/fp16 门控臂真机 8/8 用过（L647 / L835 同形态），
  旗号 0 在 `RadiusGridScan` 内此前**没有** V_S 使用者 ⇒ 自成一对。

## 3. 判据（发炮前登记，用同一时刻的 `tbest`）

- **c4 ≤ 1200 µs（−10%）或 c6 ≤ 410 µs（−10%）** ⇒ "每块每查询一次全排空"是本夜最大的单项，
  下一发按同一手法把 L1267 的 `PipeBarrier<PIPE_V>` 也并进这对旗（或把 `PIPE_ALL` 从 `RadiusPut2` 路径上摘掉）。
- **三格 ms 全在 ±0.5% 内** ⇒ 排空成本被 DMA 遮住 ⇒ 这条关闭，回去做块缓冲 ping-pong（`v523-pp`）。
- 任何 WA ⇒ 依赖没被这对旗覆盖（最可能是 `RadiusPut2` 的攒批缓冲），立刻回滚并记入纪律。

## 4. 仪器口径

- µs 四格（c1/c2/c7/c8）单发分辨率 ±3 µs；ms 三格（c4/c5/c6）±0.02%~±0.4%。**只看 ms 三格**。

## 5. 读数

sid `未发`。内核 md5 `9E7C9E92B20D27438457CAA239BB2770`（生成后回填）。
