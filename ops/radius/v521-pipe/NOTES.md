> ## 🔴 撤发（04:0x，未消耗任何额度）
>
> 本包改的是 `RadiusVecGateScan`（fp32）与 `RadiusVecGateScanHalf`（fp16）里的旗标位置。
> 04:0x 复核进臂路由时发现：`RadiusRunRange` 先试 `RadiusGridScan`，而它**只在 `ubEnd > 188 KB` 时
> `return false`**（实测 164608 B ⇒ 恒返回 true）⇒ **这两个门控臂对 c1–c8 是死代码**，
> 本包改动**精确 no-op**。已 kill 掉 04:47 的武装，未发。同理 v519 的两条"定律"作废（见
> `ops/radius/v522-vslock/NOTES.md` §0 与 `build/research/armmap/REPORT.md` §13）。

# v521-pipe —— 每块一次的全 V 排空，不该挡住本块的查询循环

血统：`v511-f2cast`（纪录包，均分 **24.867**）。

## 1. 唯一变量

`RadiusVecGateScan` / `RadiusVecGateScanHalf` 的块循环里，WAR 旗标原来是**当场 set、当场 wait**：

```cpp
PipeBarrier<PIPE_V>();
Gather(...);                                     // raw / rawF 的最后读者
SetFlag<HardEvent::V_MTE2>(0);   // WAR：下一块的 DataCopy 不得覆盖 raw
WaitFlag<HardEvent::V_MTE2>(0);  // ← 就在这里排空整个 V 管道
SetFlag<HardEvent::S_V>(0); WaitFlag<HardEvent::S_V>(0);
for (q ...) { ... }                              // 本块的查询循环
```

本包把 wait 挪到**真正的消费者**（下一块的 `DataCopy`）前面：

```cpp
if (vset) { WaitFlag<HardEvent::V_MTE2>(0); }    // ← 唯一的位置变化
DataCopy(raw, gx[base*DD], nf8);
...
SetFlag<HardEvent::V_MTE2>(0);  vset = true;     // set 点不变
...
if (vset) { WaitFlag<HardEvent::V_MTE2>(0); }    // 出循环消费最后一块的旗标
```

`vset` 是纯标量布尔，保证 set/wait 严格成对：首块不空等（未 set 就等会死锁），
出循环时把最后一块的旗标消费掉（跨 chunk 也不失衡）。`nIter == 0` 时整段是空操作。

## 2. 为什么等价

旗标语义是「V 管道的**先序**指令全部完成后置位」。`SetFlag` 的落点一字未动，
`WaitFlag` 只是被推迟到"覆写 `raw` 之前"这一次——那正是 WAR 唯一要求的顺序点。
中间插进来的查询循环读的是 `c0/c1/c2`（Gather 的输出），本来就在 Gather 之后，V 管道自身有序。

## 3. 依据：v519 刚把「一次全屏障」的价格量出来了

v519（02:48）在同样的位置**多加**了一次 `PipeBarrier<PIPE_ALL>`（每块一次）：
c7 `14.477 → 20.487`、c8 `13.173 → 18.640` ⇒ **每块一次全排空 ≈ +6 µs**（这两格块数只有个位数）。
本包就是把 v511 里**本来就存在**、且每块一次的那次全排空挪开。

## 4. 判据（发炮前登记）

- **c7 或 c8 任一 ≤ 12.0 µs**（即拿回 ≥2.5 µs）⇒ 机制成立，继续把每块剩下的两次全排空
  （`SetFlag<S_V>` 那对、`SetFlag<V_S>` 那对）按同样手法各挪一次。
- **Δ 全在 ±3 µs 噪声内**（µs 四格本来就读不出来）⇒ 看 **c4/c5/c6**：
  `c4 ≤ 1300`（−2.4%）⇒ 稠密格也在付这个排空，继续；否则本条在可读分辨率下无效，收。
- 任何 WA ⇒ 说明"set 完不当场 wait"在真机上有额外约束，**立刻回滚并把那条写进纪律**。

## 5. 读数

sid `未发`。
