# 03 · 代码导读（1 592 行内核 + 165 行 host）

> 本目录是**快照**。仓库里的真源是 `ops/radius/v373-ntab/op_kernel/radius.cpp`（同一份，md5 `7CB9B829557423C8F0D011D845853ACA`）；
> 引行号时以本目录的副本为准（两者当前一致）。
>
> 文件：`03_code/kernel/radius.cpp`（98 056 B，= 第 161 炮 `v373-ntab`，8/8 Pass）
> `03_code/kernel/op_host_radius.cpp`（165 行）；`radius_tiling.h` / `tiling_key_radius.h`；三个 CMakeLists。
> **只读参考，不需要你贴回长代码。** 改动的交付形式见 `05_report_format.md`。

## 1. 内核入口（整个计时问题的现场，L1580–L1592）

```cpp
template <typename DT_X>
__global__ __aicore__ void radius(GM_ADDR x, GM_ADDR y, GM_ADDR ptr_x, GM_ADDR ptr_y,
                                  GM_ADDR out, GM_ADDR workspace, GM_ADDR tiling) {
    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY);      // ← 只唤醒 AIV（不是 MIX）
    (void)workspace;                                     // ← workspace 恒 0，host 侧强制
    REGISTER_TILING_DEFAULT(RadiusTilingData);
    GET_TILING_DATA_WITH_STRUCT(RadiusTilingData, tiling_data, tiling);   // 一次 GM→UB 搬运
    KernelRadius<DT_X> op;
    op.Init(x, y, ptr_x, ptr_y, out);
    op.SetTiling(tiling_data);
    op.Process();
}
```

**请注意 `DT_X` 在这个函数体里只被用来实例化 `KernelRadius<DT_X>`，而 `KernelRadius<DT_X>` 的内部
（L1361–L1427）一次都没有用到 `DT_X`**：`Init()` 把所有 GM 指针都 `reinterpret_cast` 成
`uint8_t*` / `int64_t*`，dtype 是从 **tiling 里的 `isFp16` 字段**在运行期决定的。
⇒ `KernelRadius<float>` 与 `KernelRadius<half>` 是**两份逐字节相同的代码**，而 host 侧
`op def .DataType({DT_FLOAT, DT_FLOAT16})` + `ASCENDC_TPL_SEL_PARAM(context, DT_X)` 让它们**各编一份**。
（T1 的 M1 就是从这里来的。）

## 2. 路由（`RadiusRunRange`，L1214–L1262）

```
                        ┌─ !FP16 && (!seg || bx==1) && n>=256 ─┐
  RadiusRunRange ───────┤                                     ├─ RadiusGridScan<DD,false>  (成功 ⇒ return)
                        │                                     └─ RadiusVecGateScan<DD>      (UB 闸不过时的退路)
                        ├─  FP16 && (!seg || bx==1) && n>=256 ─┬─ RadiusGridScan<DD,true>
                        │                                     └─ RadiusVecGateScanHalf<DD>
                        ├─ !seg && qblk>0 ── RadiusRunRangeBlocked<DD,FP16>
                        └─ 其余（含 seg）── 逐查询标量链（二分找批 + RadiusScanQuery）
```

- `seg = (bx > 1) || (by > 1)`（L1395）。**c8 是 `bx==1 ∧ by>1` ⇒ `seg` 为真**，但 2026-11-20 通过
  "门限 no-op" 的构造性读数证明 **c8 实际走的是 `RadiusGridScan<DD,true>`**（L1226/L1245 的
  `(!a.seg || a.bx == 1)` 把它放进来了）。
- `n >= 256` 是**替换**掉原来 `n >= 2048` 的门限（L1228–L1234 的注释解释了理由：稠密臂 ≈0.156 cycle/元素，
  门控臂逐点复核 ≈40 cycle/点）。
- `RadiusGridScan` 失败的唯一原因是 **UB 预算静态闸**：`if (ubEnd > (188u*1024u)) return false;`（L980）。

## 3. 关键常量与 UB 预算

| 名字 | 值 | 位置 | 说明 |
|---|---|---|---|
| `NB` | **2048** | L941 `enum { NB = 2048 }` | 每核一次处理的最大点数；**唯一真源**（注释里的 3840/4864 是旧设计） |
| UB 闸 | 188 KB | L980 | 超了就退回门控臂 |
| 每核造表 | 2 × `min(NB,n)` 次 `SetValue` | L1041–L1067 附近 | **4.9 ns/次** ⇒ `n≥2048` 约 +17 ~ 19 µs（唯一可预算的固定项） |
| 写端 | 每槽 2 次 GM int64 标量 store | `RadiusPut` L197 | 32 B 写粒度；`a0/b0/a1/b1` 四个区间做归属 |

## 4. 模板实例数（T1 的 M1 建议在这里动手）

`RadiusGridScan<DD, FP16>` / `RadiusVecGateScan<DD>` / `RadiusVecGateScanHalf<DD>` 都是模板，
`DD ∈ {2,3}`、`FP16 ∈ {true,false}`，而 `FP16` 来自**运行期** tiling 字段 ⇒ 编译器为每个
`(DD, FP16)` 组合各生成一份完整扫描体。

```
radius<DT_X>  ×  DT_X ∈ {float, half}            → 2 份入口
  └ KernelRadius<DT_X>::Process()                → 2 份 Process
     └ RadiusRunRange<DD,FP16> × (2×2)           → 每份入口里 4 条分支各带一套扫描体
        └ RadiusGridScan<DD,FP16> + RadiusVecGateScan<DD> + RadiusVecGateScanHalf<DD>
```
⇒ **最多 8 份热循环副本**，obj 共 313 568 B（真机编出来的数）。
`DT_X` 那 2 份是**纯浪费**（代码一模一样）；`(DD,FP16)` 那 4 份是路由需要的，**不能直接删**。
⚠️ 但"删掉能省多少"**只在冷装载假设（T1 的 H3/M1）下才有意义** —— 热路径上体积 = 0
（`12_measured_laws.md` §4）。**先证明冷装载收费，再做这个改动。**

## 5. 行号地图（按功能）

| 行 | 内容 |
|---|---|
| L102 | `#define RADIUS_HAVE_VEC 1`（**在 `[CORE-BEGIN]` 之前** ⇒ 语义沙箱必须自己决定定义与否） |
| L104 | `[CORE-BEGIN]` |
| L107 | `struct RadiusCoreArgs`（全部运行期参数的聚合体） |
| L140–L196 | `RadiusBitsToFloat` / `RadiusHalf2Float` / `RadiusDist2<DD,FP16>`（**标量语义的唯一真源**） |
| L197 | `RadiusPut`（写一个槽 = 2 次 GM store，带区间归属判断） |
| L205 | `struct RadiusSeg` |
| L216 | `RadiusScanQuery`（逐查询标量链，c2 的路） |
| L356 | `RadiusLoadPoint` |
| L373 | `RadiusScanBlock<DD,FP16,QB>`（门控臂的块内逐点复核） |
| L481 | `RadiusRunRangeBlocked` |
| L519 | `#ifdef RADIUS_HAVE_VEC`（**向量段开始**） |
| L533 | `RadiusVecGateScan<DD>` |
| L720 | `RadiusVecGateScanHalf<DD>` |
| L903 | `GridDims` |
| L933 | `struct GrdChunk` |
| L947 | `RadiusGridScan<DD,FP16>`（**主力路径**：网格桶分块 + `GatherMask` 压实 + 命中的向量收集） |
| L980 | `if (ubEnd > (188u*1024u)) return false;` |
| L1211 | `#endif`（向量段结束） |
| L1214 | `RadiusRunRange`（路由） |
| L1358 | `[CORE-END]` |
| L1361 | `class KernelRadius` |
| L1430 | `KernelRadius::Process()`（按核切查询段、算四个输出区间 `a0/b0/a1/b1`） |
| L1580 | kernel 入口 |

**`[CORE-BEGIN]..[CORE-END]` 之间是"纯语义"**：沙箱只抽这一段，用自写的 `shim2dt.h`
（`GatherMask`/`Gather`/`CompareScalar`/`WholeReduceMax`/`Cast`/`Mul`/`DataCopyPad` 都是真语义实现）
在 x86 上跑，A/B 两列逐字节比。
⇒ **你改的东西只要落在这段里，就能在不碰 NPU 的情况下被验真/验假**（对错，不含时序）。

## 6. host 侧（`op_host_radius.cpp`，165 行）要点

- `blockDim = min(GetCoreNumAiv(), m)`（L108–L113）⇒ 910B3 的 AIV = 40，所以 `m ≥ 40` 的形状恒用 40 核。
- tiling 结构 `RadiusTilingData{n, m, d, k, bx, by, isFp16, ignoreSame, r, r2, qblk}`；`r2 = (r > 0) ? r*r : 0`。
- **workspace 严格为 0**，host 从不读 `ptr_x/ptr_y`（只在 kernel 里读）。
- 属性缺省：`r = 1.0`、`K = 32`、`ignore_same_index = false`。
- L70 之后有一块**已过期的"计时尺子"开发代码**（bit-coded shape probe），**不要引用它，也不要把它当成现语义**。

## 7. 两个失败变体的 diff（`03_code/diffs/`）

| 文件 | 内容 | 判定 |
|---|---|---|
| `v372_burstsink.diff`（362 行） | 只在 `seg`/`RadiusRunBurst` 路径上做写端攒批 —— **唯一成功过的一次**（第 162 炮，8/8，均分 25.48 = 我们榜上的代表分） | Pass |
| `v384_wsink3.diff`（131 行） | 把攒批普遍化到向量臂（`RadiusGridScan` 内），含 `RadiusFlushChunk`、`canB`/`canE` 门、`tv[4]` 尾值缓存 | **WA** c3 `0.9785` |

T2 就是围绕 `v384_wsink3.diff` 展开的（正文与代码见 `02_tasks/21_T2_v384_wa.md`）。
