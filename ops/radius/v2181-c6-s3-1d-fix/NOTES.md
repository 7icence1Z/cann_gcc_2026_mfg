# v2181-c6-s3-1d-fix —— 阶段 3 的 2D 跨步 `DataCopyPad` → `kW` 下 40×1D（探针炮）

> **状态：未发（本地门禁全绿；未提交判题机）。**
> 血缘：`ops/radius/v2173-c6-bisect/`（父包 `v2173`，一字节未改）。

---

## 1. 唯一变量（具体到文件与行）

`op_kernel/radius.cpp`，**阶段 3（`shHist` 分支）** 的两条 40 行 **2D 跨步** GM→UB 读：

| 父包 `v2173` | 本包 `v2181` |
|---|---|
| L4418 `DataCopyPad(u.hblk, gPH[c0], {(uint16_t)40u, sB, gapB, 0u, 0u}, padF);` | L4426–4433 `if (kW) { for r in [0,40) 1D 读 } else { 原来那条 2D 语句 }` |
| L4440 `DataCopyPad(u.hblk, gQH[c0], {(uint16_t)40u, sB, gapB, 0u, 0u}, padF);` | L4455–4462 同结构 |

新分支（`kW`）：

```cpp
if (kW) {
    for (int32_t r = 0; r < 40; ++r) {
        DataCopyPad(u.hblk[(uint32_t)(r * sLen)], gPH[(uint32_t)(r * C + c0)],
                    {1u, sB, 0u, 0u, 0u}, padF);
    }
} else {
    DataCopyPad(u.hblk, gPH[(uint32_t)c0], {(uint16_t)40u, sB, gapB, 0u, 0u}, padF);
}
```

- **`!kW`（c1–c5、c3）路径逐字节不动**：`else` 分支就是父包原语句（脚本已逐字比对）。
- 行长 `sB = sLen*4`、源行距仍 `C` 个 float、目的仍是 `u.hblk[r*sLen]` ⇒ 逐元等价。
- 计数不变：`PipeBarrier<PIPE_ALL>()` / `syncAll(` / `RadiusCsrPrefixVec<DD>(` / 2D 描述符 `{(uint16_t)40u` 相对父包 **±0**；`DataCopyPad(` 恰好 **+2**（两个新循环各 1 条语句）。
- 新增 15+9 行（含 8+1 行注释）；包体积 `356,382 → 357,887 B`（+1,505，红线 390,000）。

**为什么不是已封方向**：闭环台账里没有一条动过这个 DMA 形态；T56–T59 只做"闸门"（在阶段 3 前后强行 `return`），没有换过阶段 3 的搬运方式。

md5：

| 文件 | 父包 v2173 | 本包 v2181 |
|---|---|---|
| `op_kernel/radius.cpp` | `4fdbbaff301f32d0e4f8e105ebc8af7f` / 326,982 B | `809d4ccd3e0b581968f41dc97168ccf2` / 328,487 B |
| `op_host/radius.cpp` | `fb8dd3c10cf28c162c97ebcad409ef87` | 同父包（未改） |
| `op_kernel/radius_tiling.h` | `1036a15004028cf2b3069319c56a7618` | 同父包（未改） |
| `op_kernel/tiling_key_radius.h` | `afada4ae46bf3485043760dd0bd40bde` | 同父包（未改） |

---

## 2. 动机（T56→T59 时序）

| 炮 | 闸门位置 | 读数 |
|---|---|---|
| T56 | `sync#4` 之后 | RE（507015） |
| T57 | `sync#3` 之后 | RE |
| T58 | `sync#2` 之后 | **WA `102.671 µs`** ⇒ 阶段 1–2 干净 |
| T59 | 阶段 3 之后（父包 L4586） | RE ⇒ 507015 **严格落在阶段 3** |

阶段 3 里只有三种 DMA/同步形态：
1. 40 行 2D 跨步**读**（本包唯一的变量）；
2. 40 次 1D **写回**（L4450/L4477，父包已有）；
3. `syncAll()` #2b + 2 次 1D 读（`gPH[0]` / `gPH[bid*C]`）。

T58 已证 1D `DataCopyPad` 在 c6 上能跑（阶段 2 的 1D 写 L4399 与阶段 3 的 40×1D 写回都执行过）⇒ 2D 跨步读是本阶段**唯一没在任何 Pass 格上兑现过**的形态。

---

## 3. ⚠️ 反证：这条 2D 读并非"显然非法"

`shHist` 分支在 **c3 与 c4/c5 上也在执行同一形态**：

| 格 | 形状（本地模型/探针读出） | `C` | `sLen` | 执行核数 | 判题 |
|---|---|---|---|---|---|
| c3 | fp16 `k=64, n≈16385–20480, m≈1250` | 256 | 8 | **32/40**（`cg=32`） | Pass |
| c4 | `k=64, n∈[16384,24576), m≈1e4` | 1024 | 24 | 40/40 | Pass |
| c5 | `k=64, n≈5.7e4` | 1024 | 32 | 40/40 | Pass |
| **c6** | `k∈[9,31], n∈[4096,8192], m ≈ 1e5` | 576 或 1024 | 8/16 或 24 | 40/40 | **RE** |

⇒ 「2D 跨步 DMA 在 c6 上违规」**不能由"形态非法"推出**；只能由 c6 特有的 `(sLen, gapB)` 组合（若 c6=C=576 ⇒ `sLen∈{8,16}, gapB=2272/2240`）或 c6 特有的 UB 布局/相位效应解释。
本包因此是**探针炮**（一次只换一个形态），不是"已定位根因"。

（`sLen=8` 在 c3 上跑过 ⇒ 即使 c6 是 `C=576/sLen=8`，唯一的新东西只剩 `gapB=2272` 与 c6 的其它阶段状态。）

---

## 4. 预登记判据（发炮前写下，事后不改）

| 判题读数 | 结论 | 下一步 |
|---|---|---|
| **c6 Pass（其余 7 格不变）** | c6 的 507015 由"2D 跨步读（`sLen/gapB` 组合）"直接引起；`kW` 40×1D 是本格的正解 | 记账为"阶段 3 2D 读是 c6 根因"；把 `if (kW)` 固化为新基线，再谈提速 |
| **c6 仍 RE** | 1D DMA 也不救 ⇒ 嫌犯收窄到阶段 3 的**非 DMA**部分：`RadiusCsrPrefixVec<DD>`（`Gather` 的 `iP`/`offT`/`SetValue`）、或 `sLen>0` 核数不齐导致的屏障/状态差、或 UB 基址相位 | 下一炮把 `RadiusCsrPrefixVec` 换成标量前缀；**不要再动 DMA 形态** |
| **c6 WA** | 阶段 3 的语义被改变（`u.hblk` 行布局/`sLen` 计算错）或 `tot`/`pre` 落点错 | 用本地 §5 的 `A==B==P` 网格反查；不许当成"性能读数" |
| **其它格（c1–c5/c7/c8）任一变化** | `!kW` 路径被污染（分支/编译产物副作用） | 立即回滚；查编译器是否把 `if (kW)` 提到热路径 |

判题外的**机制判据**（本地已验）：`kW` 格新 1D 分支必须**真执行** `2×40×非空核数` 次；`!kW` 格必须 **0** 次。

---

## 5. 本地门禁（`build/v2181_verify.py`，本次新建）

```text
python -X utf8 -B build/v2181_verify.py          # 静态 + 唯一变量审计 + 语义网格
=== [v2181] 1. 静态红线
   op_kernel/radius.cpp   328487 B  CRLF=0 ctrl=0  md5=809d4ccd3e0b581968f41dc97168ccf2
   op_kernel/radius_tiling.h  1562 B CRLF=0 ctrl=0 md5=1036a15004028cf2b3069319c56a7618
   op_kernel/tiling_key_radius.h 3430 B CRLF=0 ctrl=0 md5=afada4ae46bf3485043760dd0bd40bde
   op_host/radius.cpp      24408 B CRLF=0 ctrl=0 md5=fb8dd3c10cf28c162c97ebcad409ef87
   —— 4 文件合计 357887 B（红线 < 390000）
   —— workspace[0]=0 OK；禁用 API 0；`(float)(<unsigned>)` 0
   —— 目的偏移计数 父 2 → 子 4（+2）；`if (kW) {` 父 8 → 子 10（+2）
=== [v2181] 2. 唯一变量审计
   差异块 2 个，均为 replace：L4418(1 行→16 行)、L4454(2 行→9 行)，都落在阶段 3 窗口
   PipeBarrier<PIPE_ALL>() / syncAll( / RadiusCsrPrefixVec<DD>( / {(uint16_t)40u  ±0
   DataCopyPad( +2
=== [v2181] 4. bn=40 语义网格
   case                   n     m      k  kW   G    C    hO1  A==B  B==P B==I n1dΔ  ok  nqsum
   kw9-n8192-m6000        8192  6000   9  kW   32   1024 1    True  True True 3200  40  6000
   kw9-n8192-m52028       8192  52028  9  kW   32   1024 0    True  True True 3200  40  52028
   kw11-n8192-m2200       8192  2200   11 kW   24   576  1    True  True True 3200  40  2200
   kw31-n8192-m1250       8192  1250   31 kW   24   576  0    True  True True 3200  40  1250
   kw9-n4096-m1200        4096  1200   9  kW   16   256  1    True  True True 2560  40  1200
   kw9-n4096-m2400        4096  2400   9  kW   16   256  0    True  True True 2560  40  2400
   kw7-n8192-m4000        8192  4000   7  kW   24   576  1    True  True True 3200  40  4000
   kw12-n8192-m2048       8192  2048   12 kW   24   576  1    True  True True 3200  40  2048
   k8-n8192-m2048         8192  2048   8  !kW  —    —    —    True  True True 0     0   2048
   k32-n8192-m2048        8192  2048   32 !kW  32   1024 0    True  True True 0     40  2048
   k64-n4096-m2048        4096  2048   64 !kW  32   1024 0    True  True True 0     40  2048
   f16k64-n16384-m1250    16384 1250   64 !kW  16   256  1    True  True True 0     40  1250
   RESULT: PASS
```

含义：

- **`A==B`**：A=出厂标量链（`RadiusRunRange`，不用 CSR），B=本包 40 线程臂 ⇒ **逐字节 golden 相同**；
- **`B==P`**：P=父包 `v2173` 内核同 harness 重编 ⇒ **与父包语义等价**（这是"`!kW` 不动、`kW` 等价"的强证据）；
- **`B==I`**：I=同源只加 `RadiusProbeHook(13,0)` 的插桩体 ⇒ 插桩惰性；
- **`n1dΔ`**：`kW` 格新 1D 读的执行次数，恰为 `2 站点 × 40 行 × 非空核数`（`C=256 ⇒ cg=32 ⇒ 32/40 核 ⇒ 2560`；`C≥576 ⇒ 40/40 核 ⇒ 3200`）；`!kW` 格 **0** ⇒ 分支派发精确；
- **几何覆盖**：`kW × C∈{1024,576,256} × hInO1∈{0,1}` **6/6 全覆盖**，且 `(G,C)` 与静态布局模型逐格相符（探针 14/15 的 40 核累加 ÷40）；
- `ok=40`（全核进 CSR）/ `Σnq=6000…52028=m` / `unwritten=(0,0)` / `viol=0` / `@ALN32` 0 命中。
- `k8` 一例：布局搜索装不下 ⇒ `RadiusGlobalCSR` 返回 false ⇒ 40 核**一致回退**标量链（`ok=0`），A==B 仍逐字节相同 ⇒ 回退路径也未被污染。

`shHist` 在每个 `kW` 格上都真执行（探针 `cp=40*C`、`gs=40*G` 非零），即"新分支在 `shHist==true` 的真实几何上跑过"。

**已核**：`if (sLen > 0)` 把整段包住（`syncAll()` #2b 在其**外**，L4482）⇒ `C=256` 时 8 个 `sLen==0` 的核跳过 DMA 但仍到屏障，与父包一致。

---

## 6. 两处门禁的现状（诚实记账）

1. `build/_suite_vec.py v2181-c6-s3-1d-fix` **编译失败**：`_suite` 的 shim 缺 `HardEvent::MTE2_S` 与 `MrgSort`/`MrgSortSrcList`
   （`_tu_v2181-c6-s3-1d-fix_B.cpp:3069/4063`）。同命令对父包 `v2173-c6-bisect` 给出**逐字相同的 8 条错误**
   （`_tu_v2173-c6-bisect_B.cpp:3069/3070/4063/4064/4068`，2026-12-02 08:10 实测）⇒
   **该门禁对本 lineage 已过期，不是本包的回归**。本包用 `build/v2181_verify.py`（`A==B==P` + 插桩计数）替代其语义证明力。
2. `build/v2136_gates.py` 是个 `runpy` 包装器（`python build/v2136_gates.py <脚本> [参数]`），不是包名门禁；它驱动 `build/v2173_verify.py` 时在 `v2173_B` 上编译失败（同 shim 问题）⇒ 同样不可用。

⇒ 本包的语义证据 = §5 的 12 例 `bn=40` 网格（含 golden/父包/插桩三重对照 + 执行计数）。

---

## 7. `[UNVERIFIED]`（本地判不了，必须真机/判题机回答）

- `[UNVERIFIED]` 40 次 1D `DataCopyPad` 在 c6 真机上**是否真的不触发 507015**——本地 hostsim 没有 flag/对齐/相位模型，AICore 的 `MTE2` 流水行为完全没模拟。
- `[UNVERIFIED]` 40 次 1D 相对 1 次 2D 的**耗时代价**：c6 阶段 3 的 DMA 次数从 1（读）+40（写）变成 40+40 = 80/核。按阶段 3 在 c6 的占比估算应在 `+0.5~3 µs` 量级，但**没有任何真机读数**；若 c6 从 RE 变 Pass，这点代价必须先接受（RE 无分）。
- `[UNVERIFIED]` c6 的实际布局是 `C=1024/hInO1=false`（`m≈1e5` 时的模型结论）还是 `C=576`——两种都在 §5 覆盖，但**判题机上 c6 的 `(n,m,k)` 至今未测**（T58 的 `102.671 µs` 只说明阶段 1–2 的成本）。
- `[UNVERIFIED]` `tiling_key_radius.h` 内容：本地 CPU stub 对它零校验（`ASCENDC_TPL_ARGS_SEL` 是变参宏）⇒ 只保证"与父包逐字节相同"。

---

## 8. 发炮建议

- 判据：**只看 c6 是否从 RE 变 Pass**（其余 7 格预登记必须不动）。c6 若 Pass，即便 µs 略慢也是净赚（RE 该格 0 分）。
- 若 c6 仍 RE ⇒ 下一炮换 `RadiusCsrPrefixVec<DD>` 为标量前缀（同一次只换一个变量），**不要再改 DMA 形态**。
- 若 c6 WA ⇒ 先查 `sLen`/`hblk` 行布局（§4 表第 3 行），不要当性能读数。
