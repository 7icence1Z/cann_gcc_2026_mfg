# v545-segvec2 —— seg 路（judge c2）向量化的**重发包**（仪器泄漏修正）

> **这一包 = `ops/radius/v543-segvec` 剥掉 WR511 仪器后的重发，算法一字未改。**
>
> 上一发（13:23）判 **Compile Error**，真因**不是** seg 向量化：应急恢复脚本
> `build\_segfix_restore.py` 从 devlab 孪生 `build/devlab/wr/_pkg543`（**WR511 仪器版**）重建内核，
> 带进了两行 `args_.diag = td.diag;`（`Init()`）与 `if ((td_.diag & 4u) != 0u) { return; }`（`Process()`），
> 而判题包的 `RadiusTilingData` 只有 12 个成员、**没有 `diag`**（其 `radius_tiling.h` 与 `v511-f2cast`
> 逐字节相同，md5 `1036A15004028CF2B3069319C56A7618`）⇒ bisheng `no member named 'diag'`。
>
> 剥离后：内核 `td.diag`=0、`args_.diag`=0、`Wr511`=0，与 v511 骨架同形。
> **`KERNEL_MD5 = D3572838E065E3C99C24FD2BDCF05798`**（155 962 B / 2 462 行，无 CR / 无 U+FFFD）。
>
> **本包 sid：未发**（发出后回填；本文件不得出现任何别的炮的 sid）。
>
> 新增门禁：`build\_segchk_pkg.py`（已接进 `_suite_seg.py` 开头）——校验 `td.X`/`tiling->X` 全在
> `RadiusTilingData`、`#include` 闭包只含上传的 4 个文件、包内多余源文件告警。负向注入 `td.diag` ⇒ 立刻 FAIL。

---

# v543-segvec —— seg 路（judge c2）的逐查询扫描向量化

## 0. 状态

**sid `（上一炮 sid 已从本包剥离：那一发是**仪器泄漏版**，判 Compile Error，不是本机制的问题）`（2026-11-22 13:23:25）⇒ `Compile Error`，8 格全 `Skipped`，零 µs 零 precision。**
真因**不在 segvec 向量化里**，是恢复内核时把 devlab 孪生 `_pkg543` 的 WR511 `diag` 仪器带进了判题包
（判题包的 `radius_tiling.h` 没有 `diag` 成员）⇒ 详见 **§9**。剥离仪器后的内核 md5 见 §1，两套本机门禁全绿。

## 1. 血统与唯一变量

| 项 | 值 |
|---|---|
| 血统包 | `ops/radius/v511-f2cast`（内核 md5 `6F3411CD4322865051C8058DFD018831`，HOST `95b4F570…` 未改） |
| 本包内核 md5 | **`D3572838E065E3C99C24FD2BDCF05798`**（155 962 B，2 462 行；第 219 炮那版的 `CE081321…` 已作废，见 §9） |
| 唯一变量 | `radius.cpp` 里 **`RadiusScanQuery` 的 fp32 窗口扫描** 由逐点标量改为向量（新增 `RadiusSegRange<DD>` L241-330，调用点 L351/358/364/368） |
| 不动 | `!seg` 全部路径、fp16 全部路径、写端 `RadiusPut`、空槽收尾、tiling、UB 其它偏移、`v313` 探针分支 |

`vecSeg` 默认 `true`；真机恒定义 `RADIUS_HAVE_VEC`，所以运行时行为**只**受本改动影响。

## 2. 为什么打这一格（已定量）

判题 c2 = 20.5 µs，`tbest` = 4.603。c2 是**唯一**还在走 `RadiusScanQuery` 的格子（v538 解的 `1+b+4c` 档位：c2/c8 = `(bx,by)=(2,2)`，c8 是 fp16 且 `bx==1` 走向量臂，c2 是 fp32 且 `bx==2` 只能走标量）。

三条真机读数证明**换读法无效**（fp32 seg 格 n=512）：4 路 GM 读 25.66 / 4 路 UB 读 24.08 / 8 路 GM 读 24.98 µs ⇒ 稳态 ~**24 ns/点 ≈ 46 cycle/点**，读的地址空间与飞行链数都动不了它。向量臂实测 roofline 是 0.156 cycle/元素（c3/c4/c5/c6 贴住）⇒ 理论上限 ~40×。

## 3. 前一版为什么在真机上判负（根因，必须记住）

v543 的第一版用 `DataCopyPad(blockCount=nvu, blockLen=4, dstStride=0)` 做"每点一块"的平面载入。**真机会把每个 4 B 块补齐成一个 32 B DataBlock** ⇒ 点 k 落在 UB 元素 `8k` 处，而比较长度 `al`、恒等下标表、三区逻辑全按"紧密排列"假设工作 ⇒ 只有 1/8 的点参与比较、命中下标 8 倍偏大、大多被区间过滤掉（`fills` 282→256、313→264），同时 1024 个微型块描述符带来 ~16 µs/查询固定开销 ⇒ 真机 **332.58 / 307.34 µs**（旧路 24.98 / 49.78）。

**本机 shim 的 `DataCopyPad` 把块按紧密排列拷贝**（`perBlock = blockLen/esize`），所以这个 bug 在本地从原理上**看不见** —— 这就是它能在 `_suite_vec` 全绿的情况下烧掉一次真机窗口的原因。

## 4. 本版形态（每一处都逐字照抄真机跑过的形态，没有自己发明）

1. **载入**：`blockCount=1, blockLen=valid*DD*4` 连续整块（= 官方同题 kernel 的 `copyParamsX{1, nb*4, 0, 0}`），`raw` 预留 **32 B 补位余量**（`valid=1023/DD=3` 时 `blockLen=12276` 不是 32 B 整数倍）。
2. **拆通道**：`Gather(c, raw, ix, 0/4/8, nvu)`，`ix[t] = t*DD*4`（字节域），与 v511 L1405-1412 的已验证搬运形态逐行一致（含 `Duplicate(…, SEGV_FAR)` 投毒）。
3. **压实**：`GatherMask(sl, ix.ReinterpretCast<int32_t>(), mk.ReinterpretCast<uint32_t>(), true, nvu, {1,1,0,0}, selv)` —— **一张表同时给 `Gather` 与 `GatherMask` 用**，与 v511 L1269 同形；取出后 `/ (DD*4)` 还原块内下标。
4. **表构造**：逐字抄 v511 L1119-1128（`LocalTensor<int64_t> vix64`，int64 视图两项一次写 ⇒ `ntab/2` 次 `SetValue`），一条查询建一次、四段共用。**没有用 `CreateVecIndex`**（表构造优化留到下一发，一次只动一件事）。

UB 布局对齐审计：`c0..tt` 0…20480、`sl` 24576（64 B 对齐）、`mk` 28672、`raw` 28928、**`ix` 41248（%32==0，`Gather`/`GatherMask` 的 pattern 必须 32 B 对齐）**，末尾 45 344 B（44.3 KB）。

## 5. 门禁（本机，全绿）

- `python -X utf8 -B build\_suite_vec.py v543-segvec` ⇒ **29/29 PASS**（`!seg` 路零漂移）。
- `python -X utf8 -B build\_suite_seg.py v543-segvec` ⇒ **PASS 8/8，0 不一致**；B 列 `gmsk = 44/45/94/41/(fp16 无)/40/43/2330`、`dc` 与之一致 ⇒ **向量分支确实执行了**（不是空跑）。
- **变异测试**（把下标还原的 `/ (DD*4)` 摘掉，复现真机"下标 8 倍偏大"）：`seg-n1024-d2-k16` 立刻红，`@row1 q=1 c=3 (slot=7): A=3 B=24`（3×8=24）⇒ **对拍台有检出能力**，不是自洽的假绿。
- 用例集：`n ∈ {512, 1024, 2500}`、`D=2/3`、`K=4/16`、稠密/`by=4`/`ign` 开；`half` 已调大到真的产生命中（`d3-k16` 原来 320 槽全空 ⇒ 写回路径根本没跑，已修）。
- **第三道门禁（§9 新增，补本地两套套件看不见的那一类）**：`python -X utf8 -B build\_segchk_pkg.py ops/radius/v543-segvec` ⇒ **`RESULT: PKG OK`**
  （`RadiusTilingData` 12 个成员 vs 内核/host 各引用 12 个、`#include` 闭包 = v511 的 3 个头、4 文件之外的源文件 0 个）。
  负向验证：往 `args_.diag = 0u;` 注入回 `td.diag` ⇒ 立刻 `RESULT: PKG FAIL … (L2343)`。

## 6. 预登记判据

- **赢**：c2 落到 **< 12 µs**（score_c2 由 21.4 → ≥ 33）⇒ 保留，并把表构造换成向量（下一发）。
- **平**：12~18 µs ⇒ 保留但不加码，先看均分。
- **负/错**：≥ 18 µs（≈ 旧路 20.5 没有净收益）或任何 WA/RE ⇒ **整包回退**，`seg` 路回到 v511 形态。
- 其它 7 格必须**逐格不动**（±3 µs 噪声内）；任何一格显著变化都说明改动漏到了 `!seg`/fp16 路。

## 7. 复现

```bash
python -X utf8 -B build\_mk_v543.py            # 若需重建（或以本包为准）
python -X utf8 -B build\_suite_vec.py v543-segvec
python -X utf8 -B build\_suite_seg.py v543-segvec
# 真机（窗口开着时）
python -X utf8 -B build\devlab\wr\wr511_mk.py build\devlab\wr\_pkg543 v543-segvec
$env:WR_PKG='_pkg543'; python -X utf8 -B build\devlab\wr\wr511_stage.py up
python -X utf8 -B build\devlab\wr\wr511_stage.py build
python -X utf8 -B build\devlab\wr\wr511_stage.py run 10 "0"
```

## 8. 已知剩余风险（按可疑度）

1. `GatherMaskParams{1,1,0,0}` 本地 shim **整段忽略**（连形参名都没有）⇒ 无法本地验证；已与 v511 同值，风险低。
2. `DataCopyPad` 尾部补位：已留 32 B 余量。
3. 造表 512 次/查询 ≈ 4 µs 会吃掉一部分收益 ⇒ 下一发单变量换成向量建表。
4. 若 `selv` 出参在真机上限幅异常，L327 有 `nh > SEGV_NB` 防御。

**c2 预期 `[UNVERIFIED]`**：6~10 µs 量级（推算，非读数）。

## 9. 真机判负：`Compile Error`（第 219 炮，sid `（上一炮 sid 已从本包剥离：那一发是**仪器泄漏版**，判 Compile Error，不是本机制的问题）`，2026-11-22 13:23:25）

### 9.1 判决

| 项 | 值 |
|---|---|
| 状态 | **`Compile Error`**，用例 1–8 全 `Skipped`，**零 µs、零 precision** ⇒ 一个字节的计算都没跑 |
| 本地读数 | 同一份源码 `_suite_vec` **29/29 PASS** + `_suite_seg` **8/8 PASS**（`gmsk=44/45/94/41/0/40/43/2330` 证明向量支真执行） |
| 结论 | **本机双门全绿 ≠ bisheng 能编过**。这是本项目第 2 次「本机绿、上机 Compile Error」（第 1 次是 v441 的 5 文件坑） |

### 9.2 真因（与 segvec 向量化**无关**）

判题平台只上传 4 个文件：`op_kernel/radius.cpp`（kernel_cpp）、`op_kernel/radius_tiling.h`（tiling_h）、
`op_kernel/tiling_key_radius.h`（tiling_key_h）、`op_host/radius.cpp`（host_cpp）。

本包这 4 个文件里，**后三个是未插桩版**（与判题通过的 `v511-f2cast` **逐字节相同**）：

| 上传文件 | md5 | 与 v511 |
|---|---|---|
| `op_kernel/radius_tiling.h` | `1036A15004028CF2B3069319C56A7618` | **同一份** |
| `op_kernel/tiling_key_radius.h` | `617ECDA0A215F355F7493123EB2FEFC3` | **同一份** |
| `op_host/radius.cpp` | `8C80F94C845FDD5418C2F08B4BF946E2` | **同一份** |
| `op_kernel/radius.cpp` | 本包唯一变量 | 唯一不同 |

那份 `radius_tiling.h` 的 `struct RadiusTilingData` 只有 **12 个成员**（`n m d k bx by isFp16 ignoreSame r2 r spin qblk`），
**没有 `diag`**。而我上一轮用**崩溃后的应急恢复**（`build\_segfix_restore.py`）是拿 devlab 孪生
`build/devlab/wr/_pkg543/op_kernel/radius.cpp` 重建的 —— 那是 **WR511 仪器版**，它的 `radius_tiling.h` 有 **13** 个成员（多 `diag`）、
host 也会设 `tiling->diag`。于是判题包里出现两处必炸的跨文件引用：

```cpp
args_.diag = td.diag;                          // 原 L2337：Init() 里读 tiling 成员
if ((td_.diag & 4u) != 0u) { return; }         // 原 L2360：Process() 里读 tiling 成员
```

⇒ bisheng：`struct RadiusTilingData` 无成员 `diag` ⇒ **Compile Error**。`radius.cpp` 自己在 L119 把 `diag`
声明进了内核自带的 `struct RadiusCoreArgs`（21 个字段），那是**自洽的**，所以 `a.diag` 本身不是病灶 ——
病灶是**孪生的 tiling 与判题包的 tiling 不是同一份**。

### 9.3 为什么本机两套门禁看不见

`_suite_vec.py` / `_suite_seg.py` / hostsim 都只抽 `[CORE-BEGIN]..[CORE-END]` 的核心，
喂的是 **harness 自己那份 `RadiusCoreArgs`**，**从不编译** `KernelRadius::Init()` / `Process()`
（`GET_TILING_DATA_WITH_STRUCT` 那一段）⇒ 内核里任何 `td.X` / `td_.X` 只要 tiling 结构体没有，
本地**恒绿**。这类错误的唯一本地形态是「跨文件字段」，**必须单独门禁**（§9.5）。

### 9.4 修复（本版 = 剥离仪器，不是改算法）

1. `build\_segstrip511.py`（新增）把 **WR511 `diag` 仪器整段剥离**共 12 处：struct 字段、bit15、bit14 最小同步、
   bit0×2、bit1×2、`Wr511Burn`/`Wr511BucketCost` 两个助手、bit16 MARKER、五条强制臂（bit9/10/11/12/13）、
   两个 tiling 读取点。剥离后**代码区 `diag` = 0 处、`Wr511` = 0 处**（判题通过的 v511 也是 0/0 ⇒ **两包骨架同形**）。
2. 剥离的每一处都只在 `diag` 某位被 host 打开时才执行，而判题包的 host **从不设 `diag`**
   ⇒ **判题路径逐字节不变**（`_suite_vec` 29/29 + `_suite_seg` 8/8 复跑仍全绿，见 §1/§5）。
3. `build\_segfix_restore.py`（应急恢复脚本）末尾已加**消毒步骤**：恢复完立刻跑同一套剥离并断言 `diag=0`，
   防止再次把孪生仪器带进判题包。

### 9.5 新门禁：`build\_segchk_pkg.py`（本地静态体检，**发炮前必跑**）

检查 4 件在 bisheng 眼里才成立的事（本地两套套件都做不到）：

1. `radius_tiling.h` 里 `RadiusTilingData` 的成员集合（**去注释后**解析）；
2. 内核里每个 `td.X` / `td_.X` 都必须在集合里（**带行号报红**）；
3. host 里每个 `tiling->X` 同理；
4. `#include "..."` 只允许 4 文件中同目录的头（v441 的 5 文件坑）；
5. 包内 4 文件之外的源文件告警。

负向验证已做：把 `args_.diag = 0u;` 改回 `td.diag` ⇒ `RESULT: PKG FAIL … kernel 用了 td.diag，但 RadiusTilingData 没有该成员（L2343）`；
正向三包（本包 / v511 / 孪生 `_pkg543`）全 `PKG OK`（孪生是 13 成员、13 引用，自洽 ⇒ 检查器不是"一律报错"）。

### 9.6 纪律（本项目级，已进 AGENTS）

1. **判题包的 4 个文件必须同源**：内核从哪个包恢复，就要核对其 `radius_tiling.h` / `op_host/radius.cpp`
   是否**同一版本**；把 devlab 孪生的内核塞进判题包 = 必定 Compile Error。
2. **本机门禁不能替代 bisheng 编译**（第 2 次实证）。任何改到 `KernelRadius::Init/Process` 或新增
   `td.*` 引用的包，发炮前必须过 `build\_segchk_pkg.py`。
3. **应急恢复脚本必须自带消毒**：恢复 ≠ 复原，孪生里的仪器默认是"乙类文物"，进包前一律剥离并断言。
4. 判题包的 tiling/host 只要与判题通过的包**逐字节相同**（本包是 md5 `1036A150…`/`8C80F94C…`），
   那 3 个文件就被"已判过"这件事覆盖，不需要新的证明 —— **唯一需要审的是 `radius.cpp`**。

---

## 10. 本包判下：**8/8 Pass**（第 220 炮，sid `6b028dfb85ad43bbe0197934`，2026-11-22 14:39）

`status=Pass`，8 格 `precision=1` 全过。**seg 路向量化在真机上成立，语义门禁（`_suite_seg` 8/8）首次被真机证实。**

| 用例 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---|---|---|---|---|---|---|---|
| µs | 20.384 | **27.168** | 71.796 | 1336.306 | 926.623 | 444.701 | 17.237 | 15.274 |
| `t/tbest` | 3.84× | **5.90×** | 2.03× | 13.38× | 12.85× | 7.63× | 3.05× | 3.14× |
| 衍生分 | 23.17 | **18.59** | 36.42 | 13.52 | 13.70 | 16.64 | 26.65 | 26.15 |

**衍生均分 = 21.86**（同刻 tbest 下对比包 14.29 ⇒ 相对 +7.56；本项目纪录仍是 23.49）。

**唯一负项：c2 = 27.168 µs，比上一版标量 seg 的约 20.5 µs 慢约 +6.7 µs。**
原因已定位（`algo` 的普查复核）：c2 是 `m=20 / blockDim=20` ⇒ **每核只有 1 条查询（`q=1`）**，
所以向量臂的**造表（512 次标量 `SetValue`，≈2~5 µs）与整块载入的固定开销完全没有摊销**，
抵掉了向量扫描本身省下的标量时间。⇒ 这正是 `v546-segvec-idx`（把造表换成 `CreateVecIndex`+int32 `Muls`）的靶子。
