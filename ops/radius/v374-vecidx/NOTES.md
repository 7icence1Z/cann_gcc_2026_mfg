# v374-vecidx —— 第 163 炮

> **血统** = 第 161 炮 `v373-ntab`（8/8 Pass，基点）。
> **唯一变量**：恒等表 `ixs` 的造表方式 —— `ntab` 次标量 `ixs.SetValue(e,(int32_t)e)`
> ⇒ **一条 `CreateVecIndex(ixs,(int32_t)0,ntab)`**。
> **目标格**：c1 / c7 / c2（三格都是 `n < 2048` 的固定开销格，v373 实测残余造表成本最大）。

---

## §1 为什么要动这里

第 161 炮 `v373-ntab` 的读数把三件事一次钉死了：

| 用例 | µs（v368 基点） | µs（v373 基点） | Δ | `t/tbest`（v373） |
|---|---|---|---|---|
| c1 | 39.624 | **22.340** | **−17.284 (−43.6%)** | 3.15 |
| c2 | 19.163 | **15.937** | **−3.226 (−16.8%)** | 2.98 |
| c7 | 34.387 | **22.053** | **−12.334 (−35.9%)** | 3.10 |

`v373` 只是把造表界从 `NB` 改成 `min(NB,n)`，就拿到这种量级的降幅 ⇒
**① c1/c2/c7 的 `n` 全都 < 2048**；**② 造表（每核 `2×ntab` 次标量 `SetValue`）就是这三格的固定开销主体**。
按 `−Δ/(NB−n)` 反解，残余成本约 `2n` 次存储 ⇒ c1 ≈ 8.6 µs、c7 ≈ 11 µs、c2 ≈ 15.6 µs。
本炮只摘掉两张表里的一张（`ixs`），预期 c1/c7/c2 各减约 **4.3 / 5.5 / 7.8 µs**。

## §2 两张表谁是活的（`grep` 实证，不要凭记忆）

| 表 | 定义 | 消费者 | 本炮 |
|---|---|---|---|
| `ix`（uint32，字节偏移 `e*(DD*4)`） | `radius.cpp` L1058–1060，`#if !NRC_GM_PLANE` | `Gather(...,nvu)` 拆平面 | **不动**（步长 ≠ 1，`CreateVecIndex` 造不出来） |
| `ixs`（int32，恒等 `e`） | L1065（本炮已替换） | `GatherMask(sel, ixs, ...)` L1178 | **本炮唯一改动** |

## §3 真机证据（**不是抄文档，是 910B3 实机头文件取证**，2026-11-20）

```
$A/asc/impl/basic_api/kernel_operator_vec_createvecindex_intf_impl.h:43
template <typename T>
__aicore__ inline __in_pipe__(S) __out_pipe__(V) void CreateVecIndex(
    LocalTensor<T>& dst, const T& firstValue, uint64_t mask, uint8_t repeatTime,
    uint16_t dstBlkStride, uint8_t dstRepStride)
```

* `ASCENDC_ASSERT` 的 `SupportType<T, half, int16_t, float, int32_t>` ⇒ **`int32_t` 在白名单里**。
* 三参重载的真机用法：`asc/impl/adv_api/detail/sort/topk/topk_3510_impl.h:1296`
  `CreateVecIndex(indexSrcTmp, static_cast<int32_t>(0), topKInfo.inner);`
* **本仓真机活先例**：`v344-seggm-grid` L1370 `CreateVecIndex(ix, (int32_t)s, al)` —— 在
  `RadiusVecGateScan` 的**最内层每查询循环**里，不在任何 `#if` 内，那一发 **8/8 Pass**
  ⇒ 该签名在判题机上**能编译**、在真机上**能执行**，双证。**编译风险 ≈ 0。**

## §4 为什么敢把这个 API 放到"造表位置"（**本炮同时在证伪一条旧结论**）

AGENTS 现行口径是「造表位置有罪」：第 157 炮 int32 `Muls`、第 159 炮 `Cast`、第 160 炮
`ArithProgression`、第 161 炮（`v370`，未发）—— 4 发全在同一个位置，前 3 发 case 1 即 RE。
本炮从**真机头文件**拿到两条新事实，把这条口径拆成两半：

1. **炸掉的三个全是 V 管道**（`Muls` / `Cast` / `ArithProgression` 都是 `__in_pipe__(V)`）。
   而 `CreateVecIndex` 是 **`__in_pipe__(S)`，走标量管道，不占向量管道** ⇒ 与那三发不同族。
2. **`ArithProgression` 在 c220 上很可能根本不存在**：真身只有
   `asc/impl/adv_api/detail/index/arithprogression/arithprogression_3510_impl.h`
   —— `_3510_` 是**新架构专用**实现，内部是 `__simd_vf__` + `Reg::` 寄存器风格。
   910B3 的架构名是 **`c220`**（`GatherMask` 有 `dav_c220` 目录为证）⇒ 那一发的 RE
   归因于「**API 不存在**」，而不是「位置有毒」。

⇒ 若本炮 8/8 Pass，则「造表位置有毒」应降级为「**V 管道原语**在那个位置有毒」，
`ix` 那张表也就有救（可试 `CreateVecIndex` + 别的步长手段）。若本炮也 RE，
则「位置有毒」升级为对 S 管道同样成立，造表这条线**彻底关闭**。

## §5 结果

**第 163 炮：`Runtime Error`（case 1），8 格无任何时间。**

| 项 | 值 |
|---|---|
| sid | `6affd6c085ad43bbe0dded83` |
| 时刻 | 2026-11-20 13:12:32（+08:00） |
| 判定 | **Runtime Error**，c1 即崩，c2–c8 `Skipped`（显示标记，非未执行） |
| c1 / c2 / c7 µs | 无 |

### §5.1 这一发判掉了什么（**本炮最值钱的部分**）

原假设「造表位置有毒 = **S 管与 V 管对 UB 的写序未定序**」⇒ **被否**。
本包的三条保证全部成立，然后它还是崩了：

1. **API 走 S 管**：`CreateVecIndex` 的真身是 `__in_pipe__(S) __out_pipe__(V)`
   （`kernel_operator_vec_createvecindex_intf_impl.h:43`），不占向量管道；
2. **定序干净**：`ix` 的标量循环 → `PipeBarrier<PIPE_ALL>` → `CreateVecIndex(ixs)` →
   `PipeBarrier<PIPE_ALL>`。任何时刻两个单元都不同时改同一块；
3. **容量可证不越界**：`oIX` 槽 = `NB*4` = 8192 B（64 B 对齐），`ntab = min(NB,n) ≤ 2048`，
   32 B 上取整后 `ceil(ntab/8)*8 ≤ NB` ⇒ 永不越出槽。

⇒ 剩下的解释只剩「**`RadiusGridScan` 顶层的造表序言这个位置本身**」，与用哪个原语、走哪条管道无关。

### §5.2 连带撤销一条引用

本包 §4 曾引用「本仓真机活先例 = `v344-seggm-grid` L1370 `CreateVecIndex(ix,(int32_t)s,al)`」。
**这条引用对 v374 不成立**：`grep '^\s*CreateVecIndex\s*\('` 在 v374 里只有 **1 处活调用**
（就是本炮新加的 L1097）。也就是说「`CreateVecIndex` 在本仓真机上跑过」这条证据只存在于
**v344 那个年代的内核形状**里，而 v355（`v355-mkword-novec`）已经把那一行摘掉了。
⇒ 今后引用「某 API 已脱罪」必须**同时给出当下这一版内核里的活调用行号**，不能引用历史包的位置。

### §5.3 造表线现在的完整账单（**5 发 0 胜，全部 case 1 RE**）

| 炮 | 包 | 原语 | 管道 | 结果 |
|---|---|---|---|---|
| 157 | `v365-vtab` | int32 `Muls`（`ReinterpretCast<int32_t>`） | V | **RE** |
| 159 | `v369-idxtab` | `Cast` int32↔fp32 链 | V | **RE** |
| 160 | `v371-ixarith` | `ArithProgression<int32_t>` | V | **RE** |
| 163 | `v374-vecidx` | `CreateVecIndex<int32_t>` | **S** | **RE** |
| — | `v370-ixs` | — | — | 建好未发 |
| — | `v375-ixarith2` | `ArithProgression` + 已修定序 | V | 建好，**不发**（见其 NOTES） |

**四个不同的 API、两条不同的管道、两种不同的定序写法 ⇒ 全崩在同一格。**
⇒ **停止在 `RadiusGridScan` 顶层序言处放任何非标量原语**，直到在 910B3 真机上复现并定位为止。

## §6 本地门禁（发炮前全绿）

| 门禁 | 命令 | 结果 |
|---|---|---|
| 向量段语义 | `python -B build\_suite_vec.py v374-vecidx` | **PASS 23/23**（逐字节） |
| 整 TU 语法 | `python -B build\_syn_new.py` | **rc=0**，`core=63478 B`，`tu=91907 B`，`fail = 0 / 6` |
| 上传面字节 | 4 文件合计 | **111 400 B = 27.9%**（预算 399 360 B） |
| 换行 | `radius.cpp` | `CRLF=0`，`LF=1625`，`100 674 B` |

代码增量 `+1918 B` 全在注释里（`v373` core 61 560 ⇒ `v374` core 63 478）。

## §7 安全性（三条可证性，缺一不敢发）

1. **逐元素等价**：`CreateVecIndex(dst,start,calCount)` 写 `dst[i] = start + i`
   （本地 shim 与本仓 v344 真机形态一致）⇒ `start=0` 时与 `ixs[e]=e` 逐位相同。
2. **不越出 `oIX` 槽**：向量写按 32 B 上取整 ⇒ 实写 `ceil(ntab/8)*8` 个 `int32`；
   `ntab = min(NB,n) ≤ NB = 2048` 且 `NB` 是 8 的整数倍 ⇒ `ceil(ntab/8)*8 ≤ NB`
   ⇒ 永不越过 `NB*4 B` 的槽位（32 B 写粒度律不破）。
3. **表尾垃圾项恒不被读**：两张表的读点只有 `Gather(...,nvu)` 与 `GatherMask(...,nvu)`，
   `nvu ≤ min(n−nbase, NB)` 且 `nbase ≥ 0` ⇒ 读到的下标恒 `< ntab`（`v373` 已立此证）。
4. **S→V 定序**：调用后紧跟 `PipeBarrier<PIPE_ALL>()`，再进块循环（`GatherMask` 在 L1178 读它）。

## §8 已知的残余风险

* **仅剩运行时风险**，且集中在"这个位置"这一件事上；API 存在性/签名/编译三条已由本仓真机先例覆盖。
* `ntab == 0`（`n == 0`）时 `calCount=0` —— 8 个用例都没有 `n=0`，但真机上 `mask=0/repeat=0`
  是否合法**未取证**。本炮不为此加分支（保持单变量）。
