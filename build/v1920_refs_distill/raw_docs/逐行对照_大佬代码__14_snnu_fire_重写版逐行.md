# 14 · snnu fire 重写版逐行（= 我方 fire 的新版，1269 行全文读完）

> 读的范围：**全文**（1–160 头部与入口、260–820 InitVecBufs/建表/调度、820–1269 VecSync 全部子函数与标量路径）。
> 按四问组织。这是"分配档/实例档解耦 + TQue 化 + 屏障最小化"的完整教材。

---

## 一、实现方式（骨架）

```
Process()
 ├─ 小档 totalCandidates ≤ 1024：ProcessScalarF32 / ProcessScalarBaseline（与旧版逐字相同）
 └─ 中大档：VecLoop<CHUNK_MID=256> / VecLoop<CHUNK_BIG=560>
      ├─ VecLoopPlan    ：unit = (slab, batch组)，u = slab*ng + bg
      ├─ VecLoopPrologue：预发第一组 raw + priors + BuildTables + Duplicate(one, 4N)
      └─ VecLoopRun     ：每 unit { 预发下一组 raw → DeQue 本组 → VecSync×gsize
                          → 同 slab 预发下一组 priors }
VecSync<N> = G12(AoS→SoA) → Sigma(σ+F) → Geo(几何) → G3(逆 Gather 写回 outQ)
```

**三档常量**（全部 `static_assert` 钉死）：
`CHUNK_MID=256` / `CHUNK_BIG=560`（V37：536→21.39、**560→20.12**、592→20.51、608→21.48，
云端与判题机双向确认）；`ALLOC_MID=480`（分配）≥ 实例 256（事故⑦）；
`FP32_SCALAR_CAP=512` / `FP16_CHUNK=640` 只是**搬运缓冲分档**，不是向量档位。

---

## 二、好在哪里（带实测数字）

| 手法 | 收益 | 出处行号 |
|---|---|---|
| **outQ 深度扫描**：4→6 好（22.16→21.65），6→7 差，**5 从未测过** ⇒ 补测 5（162.1KB，比 6 还小） | 分数 48.35→49.37 | `:380-386` |
| **priors 专用 TQue** 替代 `priorsBuf + PIPE_ALL` | PIPE_ALL 会排空 rawQ 在飞预取，实测代价 **~3.9μs/18%** | `:387-391` |
| **ST2 = 2N 宽 stride 平面**（soa 扩到 12 平面） | 4 条 N 宽 Mul → 2 条 2N 宽 Mul，**0.03μs/条 × 13 unit ≈ 0.8μs（3.5%）** | `:299-306` |
| **一张偏移表服务 6 个平面**（`Gather` 的 `srcBaseAddr` = 4k 标量偏移） | 表从 6N/5N 缩到 N，UB 省 **18.7KB** | `:315-317,592-594` |
| **V19：建表删掉 20+ 道 `PIPE_V`** | V 流水同核**严格按发射顺序执行**，只需 ①标量播种→向量 ②建表→Gather 两道；25 道 ≈ 0.7μs，中档每核只 1 unit ⇒ **白付 10%+** | `:562-570` |
| **FastArithProg**：标量播种 8 个 → 倍增 `Adds` 链（8→16→32→64）→ 按 64B 块复制 | 建等差表的向量写法，`count%64!=0` 回退官方 `ArithProgression` | `:529-548` |
| **VG3：`idxRawBuf_` 放最后分配并按实际用量缩** | TPipe 按调用顺序分配 ⇒ 缩最后一个不动其它地址，**纯浪费清理**（中档省 9,600B 死重量） | `:323-337` |
| **V13：raw 队列按真实 dtype 分配** | fp16 raw 块 6240B 而非 12480B，**168KB→156KB**；"UB 越小越快"（U1/V11 实测） | `:272-274` |
| **V43 FUSE_F**：`F = σo·σc = 1/((1+e^-o)(1+e^-c))` 两除合一 | one 缓冲 6N→4N；V31 的 fp16 WA 真因是 one 缩 4N 后越界，不是 FUSE_F | `:848-855` |
| **V33：F 中间积原地落 `col[4N]`** | 省 str4 整块，−2.2KB | `:933-935` |
| **V52 事故记录**：两个 TQue 成员按档选 ⇒ **全点 Fail**（time=0、profile 缺失） | 疑似未 InitBuffer 的 TQue 仍计入 UB 预留 ⇒ **只用一个 TQue** | `:377-379` |

---

## 三、不容易想到的

1. **`isPad=false` 的 DataCopyPad 会自动补齐到 32B，但 padding 不保证为零**（`:460-465`）。
   fp32 的 AoS[6]=24B 补到 32B 时，`TransDataTo5HD` 读到 UB 残留 ⇒ 点 4 精度 0.9998 WA。
   修法：`isPad=true + rightPadding=2` **显式零填充**。★ 这是 `DataCopyPad` 最阴的一处语义。
2. **`TransDataTo5HD` 的用法**：每块 64 候选重建 16 项 `srcAd/dstAd` 地址数组，
   `repeatTimes=2`（每 repeat 32 候选）**减少一半地址重建**（`:885-904`）。
   fp32 用它替代 6 条 Gather；大档 UB 放不下 8 float/候选补齐块 ⇒ 仍走 Gather（`:800-801`）。
3. **V→V 之间不需要屏障**（V49-A）：同核向量流水严格按序；且 G1 写 `[0,6N)`、G2 写 `[6N,11N)`
   **区间不相交**。每 unit 3 道冗余屏障 = 3 次全流水同步。
4. **σ 的形态被"判死"锁死**：不许改成 `σ = e^x/(1+e^x)`，|x|>88 上溢 inf ⇒ NaN（`:926`）。
   —— 与我方 swiglu "Mins(-x,80) 钳位"是**两种相反的取舍**：他选禁改（保逐位一致），xju 选钳位。
5. **`PipeBarrier<PIPE_MTE2>` 不能替代 TQue**：它只做 MTE2 流水内部排序，**不阻塞标量**，
   V 会抢在数据落地前读——V62/V63/V64 全 WA 的根因（`:390-391`）。
6. **unit 排序 = slab 优先**（`u = slab*ng + bg`）：同一 slab 的 unit 在同一核上连续 ⇒
   priors 每 slab 只搬一次；且只在 `slabFirst` 时预发下一 slab 的 priors（`:755-762`）。

---

## 四、容易想错的

| 陷阱 | 正解 |
|---|---|
| 分配档 = 实例档 | **必须 ≥**（`static_assert(N >= CHUNK_MID, "事故⑦")`）；UB 按 480 分配、实例 256 跑 |
| outQ 深度"越大越好" | 4→6 好、6→7 差、5 未测 ⇒ **凡两档都不动的维度，中间必须插点**（V27：520/600 平，560 最好） |
| `PIPE_ALL` 能用窄屏障替 | **不行的地方**：等"块自己的 MTE2 事件"必须走 TQue；`PIPE_MTE2` 不阻塞标量 |
| Gather 表 stride 可变 | **必须 === 实例档 N**，与 soa 平面 stride 恒等（事故⑦ 的另一半） |
| 残余 batch 分支要处理 | Host 的 `totalCandidates` 恒 = bDim×nDim，rem 恒 0 ⇒ **分支从未被触发，直接删**（`:633-634`） |
| fp16 σ 可以进 half 域 | **不行**（V38/V39 两次实测：half 域 σ 本身不满足 2e-3）⇒ 计算域恒 float，写回前才 Cast |
| 建表屏障"求稳多加" | V19：V→V 按序可见，25 道里 23 道是白付的；**只留跨流水两道** |
| `str4` 单独一块缓冲 | V33：中间积原地写 `col[4N]` 复用 |
| 两个 TQue 按档选成员 | V52 全点 Fail ⇒ 一个 TQue 统一深度 |

---

## 五、对我方的直接行动项

1. **拿这份替换本地 1886 行旧版**（旧版的 800 行 ProcessGather 残留、`SMALL_CASE_CAND` 运行期阈值、
   每 unit 2~3 道 `PIPE_ALL`，全部已被它修掉）。
2. 本地 `ComputeScalarF32` 与它的 `ScalarDecodeCore/ComputeScalarF32`（`:1152-1222`）**逐字同源**——
   小档不用动，只合中大档。
3. 它的注释就是"迭代台账"的模板：**每版一行 + 实测数字 + 根因 + 回滚依据**。
