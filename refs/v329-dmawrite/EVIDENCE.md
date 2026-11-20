# v329-dmawrite 静态证据清单（`file:line`，逐行对手册核）

> 这份清单存在的理由：`op_kernel/radius.cpp` 里 [v329] 新增的真机代码（`RadiusBlockSink`，
> `radius.cpp:703-799`）在本地**一行都跑不到**（本地构建定义 `RADIUS_IOMODE` ⇒ `args_.wcap = 0`
> ⇒ `RadiusCanBlock` 恒假 ⇒ 全走标量）。所以它只能靠**人眼 + 手册 + 仓内先例**三样来担保。
> 全部行号以 `ops/radius/v329-dmawrite/op_kernel/radius.cpp` 为准（raw-LF 口径，1076 行）。
>
> 本清单里的每一条都做成"**主张 → 行号 → 依据**"三段式；凡是没有仓内先例的，单列在 §5。

---

## 1. `SetFlag` / `WaitFlag` 配对总表（**5 个 event，11 处调用**）

| # | 事件 | `FetchEventID` | 置位（`SetFlag`） | 等待（`WaitFlag`） | 配对是否闭合 |
|---|---|---|---|---|---|
| 1 | `S_MTE3`（buf 0） | L719 `evS0_` | L764（`cur_==0`） | L765（同） | **相邻闭合**：置位后立刻等，然后才发 DMA |
| 2 | `S_MTE3`（buf 1） | L720 `evS1_` | L764（`cur_!=0`） | L765（同） | 同上 |
| 3 | `MTE3_S`（buf 0） | L721 `evD0_` | L770（`cur_==0`） | L734（下次复用 buf 0） / L779（`Drain`） | **延迟闭合**：见 §2 |
| 4 | `MTE3_S`（buf 1） | L722 `evD1_` | L770（`cur_!=0`） | L734（下次复用 buf 1） / L783（`Drain`） | 同上 |
| 5 | `V_S` | L723 `evV_` | L749 | L750 | **相邻闭合**：`Duplicate` 落地前不许 `SetValue` 读改写 |

### 1.1 为什么 `S_MTE3` 必须紧贴（L764-765）

`SetValue` 走**标量 pipe**，`DataCopy` 走 **MTE3**；两者没有数据依赖的静态证明，
隧道靠 `S_MTE3` 这一刀。`v302-multibatch-dma` 的同位写法是 `radius.cpp:341-342`
（`SetFlag` 紧跟 `WaitFlag`，再 `DataCopyPad`）⇒ **同一编译器上已被真机接受**。

### 1.2 为什么 `V_S` 也必须紧贴（L749-750）

`Duplicate`（`radius.cpp:744`、`746`）是 **V pipe** 的写；随后 `Put` 里的 `SetValue`
（`L756-757`）是 **S pipe** 的写，落在**同一块 UB**。若 V 还没落地就 SetValue，是典型的
"相邻 UB 读写无同步" ⇒ 上届四次真机炸机的同一条病。中间还插了 `PipeBarrier<PIPE_V>()`
（`L748`）作为同 pipe 的双保险。

### 1.3 `evV_` 会被反复置位，为什么不会溢出

`SetSeg` 的 `SetFlag<V_S>`/`WaitFlag<V_S>` 是**成对紧贴**的：函数返回前一定已经等过
⇒ 同一 ID 不会出现"两次置位一次等待"。`evS0_/evS1_` 同理（L764/L765）。

---

## 2. 延迟闭合的 `MTE3_S`（本包唯一的**新**同步模式）

`FlushSeg` 只**登记**（L770 `SetFlag` + L771 `pend_[cur_] = true`），**不当场等**，
目的是让 DMA 与下一段的扫描（标量）重叠。三个清偿点：

| 清偿点 | 行号 | 触发条件 | 覆盖情形 |
|---|---|---|---|
| 复用同名缓冲区 | L733-736 | `if (pend_[cur_])` ⇒ `WaitFlag(evD0_/evD1_)` | 双缓冲交替 ⇒ 第 n+2 段开工前，第 n 段必已落地 |
| 核退出 | L777-786 `Drain()` | `pend_[0]` / `pend_[1]` 各自等 | 最后 1–2 段 |
| 调用方 | L1059-1061 | `if (bsinkReady_) { bsink_.Drain(); }` | 只在 `Process()` 末尾一次 |

**为什么不会挂死**：
- `cur_` 在 `SetFlag` 处（L770）与 `WaitFlag` 处（L734）**取的是同一个值**：
  L770 用 `cur_` 之后才在 L772 `cur_ ^= 1`；L734 读的是当前 `cur_`。两者按"同一个缓冲区 ↔
  同一个 event ID"一一对应（`evD0_ ↔ buf 0`、`evD1_ ↔ buf 1`）。
- 每个 ID 任意时刻最多 1 个未清偿置位：`pend_[i]` 只在 L771 置真、在 L735 / L780 / L784 置假。
- `FlushSeg` 若因 `len_ <= 0` 提前返回（L762），**既不置位也不置 `pend_`** ⇒ 与 L733 的判据同源。
- `SetSeg` 若因 `len_ <= 0` 提前返回（L739），不预填、不 flush ⇒ 无任何写发生（L753 的 `Put`
  也不会被调用，因为没有槽）。

**为什么必须 `Drain()`**：核函数返回后 UB 会被回收；若最后两条 DMA 还在飞，属于
"核退了、搬运还在飞"，真机上是 UB 被踩 / 结果缺尾的经典成因。

---

## 3. `DataCopy` 的 count 取整链（**本包最容易被静默丢数据的一处**）

```
DataCopy(g0_[base_], lt_[off], n)          radius.cpp:766-767   （row1 同，L768-769）
   n     = len_                            L763                 —— **元素数**，不是字节数
   off   = RadiusOffSlots(SlotPerBuf, cur_, row)  L222-224       = (2*cur_+row)*2048
```

| 断言 | 依据 | 行号 |
|---|---|---|
| `count` 的口径是**元素数** | `docs/research/vector_api.md` L21/L99/L309（`DataCopy(dst, src, count)`） | — |
| `count*8` 必须是 32 B 的整数倍，否则**向下取整丢尾** | 同上；`sim.cpp` P3 把这张取整表钉死（`cnt=1/2/3` ⇒ 搬 0 槽） | sim.log `[P3]` |
| `n = len_` 恒为 4 的倍数 | `RadiusCanBlock` 先查 `(a.k & 3) != 0` ⇒ 拒（L248），再查 `(s & 3)`（L252）、`((t-s) & 3)`（L253）；而 `k%4==0 ⇒ s=q0*k`、`len=(q1-q0)*k` 也必然是 4 的倍数（`sim.cpp` P5 给了 6027 组穷举证明） | L248/L252/L253 |
| `len_` 的两个来源都过同一个门 | ① `sk.SetSeg(qs0*a.k, (qs1-qs0)*a.k)`（L579，逐查询路径）② `sk.SetSeg(i0*a.k, nq*a.k)`（L554，分块路径，`nq <= qb`）——**两者都只在 `RadiusBlockSink` 是 sink 时可达**，而它只由 `RadiusCanBlock` 为真时选出（L878-883） | L554/L579/L878 |
| `off % 4 == 0`（UB 侧 32 B 对齐） | `2048 % 4 == 0` ⇒ `off` 是 2048 的倍数 | L705/L222 |
| `base_ % 4 == 0`（段首 32 B 对齐） | 同 `n` 的论证：`base_ ∈ {qs0*k, i0*k}` | L737-738 |
| GM 侧无对齐要求 | 手册：`DataCopy` 的 GM 端按元素地址，不要求 32 B | — |
| 不越界写 | 段 ⊆ `[a0,b0)` 且 ⊆ `[a1,b1)`（L254-255），而这两段是 v273 切好的**本核独占**槽区间 ⇒ 段尾不会落到别人的槽上 | L254-255 |

---

## 4. `Duplicate` 的 32 B 落盘粒度（第二个"手册与直觉不一致"处）

```
Duplicate<int32_t>(lt32_[off*2], -1, n32)   radius.cpp:744-745 / 746-747
   n32 = 2*len_                              L743                      （int64 的 -1 = 两个 0xFFFFFFFF）
   off*2 = RadiusOffSlots(...)*2             L744                      （int32 视图的偏移）
```

| 主张 | 依据 |
|---|---|
| `Duplicate` 的落盘粒度是 **32 B，不按 `calCount` 截断** | `docs/research/vector_api.md` L297/L317（转引 `refs/eigh-project/AGENTS-旧项目交接全文.md:404`） |
| `n32*4 = len_*8` B，`len_%4==0` ⇒ **恰是 32 B 的整数倍** ⇒ 向上取整为 0，不会溢出到邻区 | 同上 + `len_%4==0`（§3 同一条论证） |
| 最坏偏移不越界 | `off*2 + n32 ≤ (2*1+1)*2048*2 + 2*2048 = 16384` = 65536 B ÷ 4 B ⇒ 恰好是 TBuf 末尾（`L707 UbBytes = 4*2048*8 = 65536`） |
| 两行预填互不重叠 | `RadiusOffSlots(lc,cur,0) = (2cur)*lc`、`..._1 = (2cur+1)*lc`，区宽 `lc` ⇒ `sim.cpp` P4 逐对验证 |

**这一条是本包最危险的假设**：若 `len_` 出现非 4 的倍数，最后一次 `Duplicate` 会把 64 KB TBuf
写穿（`ACL error 507035` 一类 vector core exception）。防线是 §3 的同一道门（L248/L253）。

---

## 5. 仓内先例（同一编译器真机编译/跑过）与**无先例**的部分

`ops/radius/v302-multibatch-dma/op_kernel/radius.cpp` 是第 116 炮（真机 TP1 Pass）的包，
它用到的 API 与本包逐一对照：

| 本包用法 | 行号 | v302 先例 | 结论 |
|---|---|---|---|
| `TPipe` 作成员 + `InitBuffer(buf_, 65536)` | L714/L789 | `L353` + `L322` | ✅ 有先例 |
| `TBuf<TPosition::VECOUT>` | L790 | `L354` | ✅ |
| `buf_.Get<int64_t>()` | L715 | `L323` | ✅ **int64 张量可以建** |
| `LocalTensor<int64_t>::SetValue(uint32_t, int64_t)` | L756-757 | `L329-330` | ✅ **int64 的 SetValue 存在** |
| `GlobalTensor<int64_t>::SetGlobalBuffer(__gm__ int64_t*)` | L717-718 | `L321`（`L318` 的参数类型） | ✅ |
| `FetchEventID(S_MTE3)` / `(MTE3_S)` | L719-723 | `L324-325` | ✅ |
| `SetFlag/WaitFlag<S_MTE3>` 紧贴 | L764-765 | `L341-342` | ✅ |
| `SetFlag/WaitFlag<MTE3_S>` | L770/L779 | `L345-346`（当场等） | ⚠️ 本包**延迟**等（§2） |
| `DataCopy(g, lt, count)`（**元素数**） | L766-769 | `L343-344` 用的是 `DataCopyPad(..., DataCopyExtParams{1, bytes, 0,0,0})`（**字节数**） | ⚠️ **无同款先例** |
| `Duplicate<int32_t>` + `PipeBarrier<PIPE_V>` | L744-748 | v302 无向量指令 | ⚠️ **无先例** |
| `buf_.Get<int32_t>()`（同一 TBuf 的第二个 dtype 视图） | L716 | 无 | ⚠️ **无先例** |

⇒ 三个 ⚠️ 就是本包"编译期最可能报错"的全部清单（另见 `NOTES.md` §7.1 的对冲方案）。

---

## 6. 门控的**单向性**（假阳性 0、假阴性可接受）

`RadiusCanBlock`（L244-258）每一条都是"**不成立就回退**"，没有一条是"成立就一定对"的反向承诺
以外的推理。逐条对应：

| 行 | 条件 | 不成立时的后果 | 依据 |
|---|---|---|---|
| L246 | `!a.seg` | 多批/接缝批落回标量 | 多批路径的窗口是 `[px[b], n)` + 回绕，段不连续 |
| L247 | `wcap > 0` | 本地/旧驱动恒假 ⇒ **构造性 no-op** | `NOTES.md` §7.2 |
| L248 | `k%4==0` | 32 B 取整丢尾 | §3 |
| L251 | `t > s` | 空段不开段 | `sim.cpp` P1 的 `empty` 分支 12150 次 |
| L252/L253 | 段首/段长 32 B | 见 §3（**结构性不可达**，P5） | `sim.cpp` P5 |
| L254/L255 | 段 ⊆ 两行窗口 | 越界写邻核的槽 | v273 的切核不变量 |
| L256 | `<= wcap` | UB 装不下 | `RadiusWorstSegSlots` L229-235 |

**唯一的调用点** = `radius.cpp:878`。它之前没有任何写发生，之后要么整段 DMA、要么整段标量
⇒ "半段 DMA 半段标量"这种最难查的状态在结构上不存在。

---

## 7. 本地能证 / 不能证（一句话各自）

| 事项 | 本地能不能证 | 用什么 |
|---|---|---|
| 段拼得对、32 B 对齐、归属区间不串 | ✅ 能（纯算术） | `build/research/dmawrite/sim.cpp`（80 700 组 / 68 748 断言 / 0 反例） |
| 块化路与标量路**逐槽等价**（含多核拼块） | ✅ 能（真 CORE 代码 + 模拟 UB/DataCopy） | `eqv_main.inc`（9 660 890 条断言 / 0 反例） |
| 语义（题面契约）没动 | ✅ 能 | hostsim `519 用例, 64 处不一致` 与 v325 **逐字节同**；S6 = `wrap-attr-global-scan-beyondclamp` |
| `SetFlag/WaitFlag` 在真机上真的按序 | ❌ 不能（本地无 pipe 模型） | 本清单 §1/§2 + v302 先例 |
| `DataCopy`/`Duplicate` 的真实落盘粒度 | ❌ 不能 | 手册（§3/§4） |
| 是否更快 | ❌ 不能（新代码本地不可达） | 只能上真机读 µs（`NOTES.md` §5） |
