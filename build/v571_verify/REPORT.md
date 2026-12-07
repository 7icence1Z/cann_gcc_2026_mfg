# v571-scratch-sort —— 真机编译 + 逐字节对拍报告

* 目标包：`ops/radius/v571-scratch-sort/`（从零自写，本报告全程**未改一个字节**）
* 真机：devlab **910B3** + **CANN 9.2.1**（`/usr/local/Ascend/cann-9.2.1/aarch64-linux`）
* 基线臂：`ops/radius/v550-seghalf/`（同机编译、同 harness、同夹具）
* 规程：`lock.py acq` → `up`/`boot`/`build`/`poll`/`comp`/`run`（`up` 与 `build` 两次独立调用）→ `lock.py rel`；
  每次 `up` 前 `rm -f` 陈旧 chunk，`up` 后逐文件 `stat`+`md5sum` 与本地比对；双臂靠 `LD_LIBRARY_PATH` **与**
  `ASCEND_CUSTOM_OPP_PATH` 同时切换（`a2_run.sh` 的 `$V/install/op_api/lib` 是错的，未使用其计时段）。
* 台账：`build/v571_verify/stage571.py`（驱动）、`cmp571.py`（对拍/复算）、`out/`（OUTBIN 与差分）、
  `pkg571/`（**全部 glue 改动只在这里**）、`out/glue_diff.txt`（原包↔staged 的 unified diff）。

---

## 0. 结论

**不可上台。** 编译、安装、双 dtype 派发、无 RE 都已打通（4/6 夹具与 v550 **逐字节完全相同**），
但 **F2 稳定错 20/640**（落位序「窗口优先」与基线「全局 F 前 c 个 ++ 回绕」不同，**语义层**），
且 **F6 抖动 4~8/600**（核尾一条查询的 row1 整块**没写出去**，哨兵证明是漏写，**同步/写回层**）。

| 判据 | 结果 |
|---|---|
| 真机编译 + 安装 | ✅ `configure rc=0` / `build rc=0` / `install rc=0` / `SUCCESS` |
| 无 Runtime Error | ✅ 6/6 夹具 `rc=0`（最初 6/6 全 `rc=507035`，根因已定位并绕过，见 §5.3） |
| 双 dtype 真进内核 | ✅ fp32（F1/F2/F4）与 fp16（F3/F5/F6）都产出与基线可比的 OUTBIN |
| 逐字节相同 | **4/6**：F1 F3 F4 F5（F1/F4/F5 与基线同 md5；F3 同 md5） |
| 不一致 | ❌ F2 稳定 20/640；❌ F6 抖动 4~8/600 |

---

## 1. §① 编译结果与构建层改动清单

### 1.1 目标包原封不动

| 文件 | 原包 md5 | 字节 | staged md5 | 字节 | 是否改 |
|---|---|---|---|---|---|
| `CMakeLists.txt` | `4b962bf68579a72538511404c5ee7ebf` | 390 | 同 | 390 | 未改 |
| `op_host/CMakeLists.txt` | `8fe847f485347a13c04f6faca721c014` | 599 | 同 | 599 | 未改 |
| `op_kernel/CMakeLists.txt` | `a24f638f4d4a7bcc75a0c6b287d9dc67` | 293 | 同 | 293 | 未改 |
| `op_kernel/radius_tiling.h` | `aec8b8024c2675d1ca34b53c35f8a9f7` | 1193 | 同 | 1193 | 未改 |
| `op_host/radius.cpp` | `a5cfeea07db811f96edf6cdb2a384342` | 5990 | `3a9c2dc65786f7487082e7dd7acdee15` | 6807 | **接口层 3 处** |
| `op_kernel/radius.cpp` | `ef63b6add852574d59231538aef0877b` | 15288 | `559ffbc942d262ec4f43e2841ef9d95a` | 16475 | **胶水 2 处 + 编译开关 1 处** |

两处改动的总规模：`op_host/radius.cpp` **+14/−8 行**、`op_kernel/radius.cpp` **+13/−0 行**（含注释）；
unified diff 全文见 [`out/glue_diff.txt`](out/glue_diff.txt)。**算法体（`ss571::Scan` 的扫描/压实/落位）一字未动。**

### 1.2 改动逐条分类

| # | 位置 | 改动 | 分类 | 为什么必须 |
|---|---|---|---|---|
| fix1 | `op_host` InferShape | `yShape->GetStorageShape().GetDim(0)` → `yShape->GetDim(0)` | **接口层（构建）** | `GetInputShape()` 返回 `const gert::Shape*`，该类型无 `GetStorageShape()`。原话编译错：`'const struct gert::Shape' has no member named 'GetStorageShape'` |
| fix2 | `op_host` TilingFunc（2 处） | `kDefaultK` → `optiling::kDefaultK` | **接口层（构建）** | 此处位于 `namespace ge`，名字在 `namespace optiling`。原话：`'kDefaultK' was not declared in this scope; did you mean 'optiling::kDefaultK'?` |
| fix3 | `op_host` OpDef 5 条 IO | 每条 `DataType`/`Format` 列表补成**等长 2 项** | **接口层 / opbuild 契约** | opbuild 由 DataType 列表长度推 dtype 组合数，要求**所有** Input/Output 等长；原包 `(2,2,1,1,1)` ⇒ 0 组 ⇒ fatal `opbuild ops error: The dtype size of input[0] of op Radius is 0.`（语义零变化：INT64 恒 INT64） |
| fix4 | `op_kernel` 入口 | 补 `KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIV_1_0)` + `REGISTER_TILING_DEFAULT(RadiusTilingData)` | **胶水层** | 没有它 `GET_TILING_DATA_WITH_STRUCT` 无处展开，bisheng 原话：`.../op_kernel/radius.cpp:309:33: error: 'RadiusTilingData' does not refer to a value`，随后 `use of undeclared identifier 'td'` ×20。逐字抄 v550 入口同位置（L2505/L2507） |
| diag1 | `op_kernel` 文件头 | `#define SS571_SCALAR_IXS 1` | **构建层 / 编译开关**（**包作者自己预置的宏**） | 避开 `CreateVecIndex` 的 UB 位置坑，见 §5.3。两条路径造出的恒等表**内容相同**（`0..L_-1`），语义等价；不开这一开关，6/6 夹具全部 `rc=507035` |

> 结论性事实（本轮实测，供后人少走弯路）：本框架 **不需要** `ASCENDC_TPL_SEL` / `tiling_key_radius.h`，
> 决定 opbuild dtype 组合数的是 **OpDef 的 DataType 列表长度**；非模板 `extern "C"` 入口配
> `KERNEL_TASK_TYPE_DEFAULT`+`REGISTER_TILING_DEFAULT` 即可，两个 dtype 组合各生成一份 identical 的 kernel 二进制。

### 1.3 编译与安装

```
configure rc=0
build   rc=0     (cmake -S proj -B proj/build -DCANNJUDGE_COMPILE_JOBS=8 ; cmake --build ... --parallel 8 --target binary package)
install rc=0     (<pkg>.run --quiet --nox11 --install-path=<install>)
SUCCESS
```

install 树（两臂各一份，独立）：`vendors/custom/op_api/lib/libcust_opapi.so`（md5 `d6410633d80bd4b18e2075856ff9833f`）、
`.../op_api/include/aclnn_radius.h`、`.../op_impl/ai_core/tbe/op_tiling/liboptiling.so`、`.../bin/set_env.bash`。

| 产物 | v571-scratch-sort | v550-seghalf（基线对照） |
|---|---|---|
| `op_host/.../cust_optiling.dir/radius.cpp.o` | **374 232 B** md5 `9194a910a47d96a9b9b3ac75844fd89a` | 501 408 B md5 `8ce7e99bbada483ac9650d6cecfdd9bf` |
| `op_host/.../cust_opapi.dir/__/autogen/aclnn_radius.cpp.o` | 49 408 B | 49 408 B |
| kernel `.o`（`Radius_22c53a4a…`） | **30 440 B** | 461 112 B |
| kernel `.o`（`Radius_815ed795…`） | **30 440 B** md5 `f303679551eabb369babf842ed04ea42` | 461 112 B md5 `a43a4619a9a0cbed9d8f1db7479bc6d0` |
| 内核源码 md5（= 真机编进去的那份） | `559ffbc942d262ec4f43e2841ef9d95a` | `1f13c83ed2bda18bb725166ad6e406e2` |
| 安装树 `op_api/lib/libcust_opapi.so` | `d6410633d80bd4b18e2075856ff9833f` | **同一 md5（薄 shim，与算子实现无关）** |

> **手臂身份只认 `.o`**（本轮实测的口径）：`libcust_opapi.so` 在两臂（乃至本队其它四棵树）里 md5 完全相同，
> `kernel_md5.txt` 只是构建脚本文本，OUTBIN 只证语义 —— 只有 build 出来的 **kernel `.o` 的 md5/字节数**随代码真变。
> 交叉验证：本次 p550 臂的 `.o` md5 `a43a4619…` 与 `ubdeep` 在自己私有树上编出的 v550 `.o`（461 112 B，`a43a4619…`）**逐字节相同**
> ⇒ 两条独立链路对同一源码给出同一产物，编译环境可信。

两份 kernel `.o` 大小完全相同 ⇒ 非模板入口 + `td.isFp16` 运行期分派确实只编出一份同样代码（两个 dtype 各引用一次）。

---

## 2. 夹具与基线

6 个夹具（fp32/fp16 各 3 个，单批 4 个 + 多批 2 个，D=2/3，含 tail 块），由 `build/v571_verify/mkfx.py` 生成：

| 夹具 | m | K | n | D | bx | by | r | dtype | 输出元素 |
|---|---|---|---|---|---|---|---|---|---|
| F1 | 75 | 8 | 1024 | 3 | 1 | 1 | 0.061547 | fp32 | 1200 |
| F2 | 20 | 16 | 1024 | 2 | 2 | 2 | 0.035262 | fp32 | 640 |
| F3 | 20 | 16 | 256 | 2 | 1 | 2 | 0.049868 | fp16 | 640 |
| F4 | 200 | 64 | 4096 | 2 | 1 | 1 | 0.024934 | fp32 | 25600 |
| F5 | 200 | 64 | 2048 | 3 | 1 | 1 | 0.097699 | fp16 | 25600 |
| F6 | 75 | 4 | 256 | 3 | 1 | 1 | 0.097699 | fp16 | 600 |

**基线自证（先做、必须先做）**：`ref.bin` = **v550 在真机上跑出来的 OUTBIN**（不是任何本地生成器的输出；
`build/_entrysplit/genfx2.py` 的 golden 是坏的，实测 4760/4800 不符，已弃用）。
基线臂在本 harness 上 **6/6、共 20 次运行全部 `rc=0` 且 `0 mismatch`，OUTBIN md5 恒等于 `ref.bin`**
⇒ 链路（夹具、driver、库路径切换、OUTBIN 落盘）无污染，任何 p571 的差异只能归因于 p571。

---

## 3. §② 六夹具逐字节对拍表

`rc` = aclnn 调用返回码；`OUTBIN md5` = 落盘输出前 16 位；`mismatch` = 与 `ref.bin` 不同的 `int64` 元素数；
p571 臂 kernel md5 恒为 `559ffbc942d262ec4f43e2841ef9d95a`（每次运行都由 `=== arm=` 行确认，与上传后 `md5sum` 一致）。

| 夹具 | dtype | 形状 | 臂 | rc | OUTBIN md5 | mismatch | 首个差异槽 |
|---|---|---|---|---|---|---|---|
| F1 | fp32 | m75 K8 n1024 D3 b1/1 | p550 | 0 | `bc5fbc320a221726` | 0/1200 | — |
| F1 | | | **p571** | 0 | `bc5fbc320a221726` | **0/1200** | **逐字节相同** |
| F2 | fp32 | m20 K16 n1024 D2 b2/2 | p550 | 0 | `464c097992ac5bea` | 0/640 | — |
| F2 | | | **p571** | 0 | `7146244d31bbfe0d` | **20/640** | `e480 row1 q10 slot0: 542 vs 52` |
| F3 | fp16 | m20 K16 n256 D2 b1/2 | p550 | 0 | `2b6f47a15d09bf69` | 0/640 | — |
| F3 | | | **p571** | 0 | `2b6f47a15d09bf69` | **0/640** | **逐字节相同** |
| F4 | fp32 | m200 K64 n4096 D2 b1/1 | p550 | 0 | `96312891062621fa` | 0/25600 | — |
| F4 | | | **p571** | 0 | `96312891062621fa` | **0/25600** | **逐字节相同** |
| F5 | fp16 | m200 K64 n2048 D3 b1/1 | p550 | 0 | `bdecefadfcc783e7` | 0/25600 | — |
| F5 | | | **p571** | 0 | `bdecefadfcc783e7` | **0/25600** | **逐字节相同** |
| F6 | fp16 | m75 K4 n256 D3 b1/1 | p550 | 0 | `eb2404eca659ffad` | 0/600 | — |
| F6 | | | **p571** | 0 | `b9002a5a998ab19e` / `4ef26f87afbe442b` / `eb2404eca659ffad` | **4~8/600（抖动）** | `e488 row1 q47 slot0: 0 vs 117`（另一轮是 q55） |

每个夹具每臂 `reps=2`；F1–F5 在两轮独立运行（不同 tag）中结果**完全一致**（OUTBIN md5 逐轮相同）。
F6 的抖动与 4 种构建状态无关（见 §5.2），单独统计。

---

## 4. §③ 双 dtype 派发确认

| dtype | 夹具 | 派发证据 |
|---|---|---|
| fp32 | F1 / F2 / F4 | kernel md5 一致 + `rc=0` + 产出 OUTBIN；F1/F4 与基线**逐字节相同** ⇒ 计算真的在设备上执行（不是空跑/静默回退） |
| fp16 | F3 / F5 / F6 | 同上；F3/F5 与基线**逐字节相同** ⇒ fp16 解码路径（`half → float` cast、`yh_` 块读）正确 |

同一套 install 树里两个 dtype 组合共存、`aclnnRadius` 单次注册即接受两种 dtype ⇒ OpDef 的 2×2 dtype 列表生效。

> ⚠️ 自证口径修正：driver 打印的 `LIB aclnnRadius from …` 取的是 `dladdr(&aclnnRadius)`，在可执行文件里命中的是
> **PLT 桩**，所以它恒报 driver 自己的路径 —— **这条不能当「哪套 install 树被加载」的证据**（本轮实测已确认）。
> 手臂身份只认 **kernel `.o` 的 md5/字节数**（`f3036795…`/30 440 B vs `a43a4619…`/461 112 B；`libcust_opapi.so`
> 在两臂里 md5 相同，因为它只是薄 shim）。语义层面另有两条旁证：① p571 的内核 md5 随我改源码而变、行为随之变
> （`rc=507035` → `rc=0`）；② **两臂在同一夹具上给出不同 OUTBIN**（F2：`464c0979…` vs `7146244d…`），
> 且各自与对应 numpy 语义**逐元素全等**（`head` / `wrap`）—— 若两臂加载的是同一套实现，这种差异不可能出现。
另外 v550 臂在同一 harness 上一直走的是 fp32+fp16 双派发并通过 ⇒ 派发口径本身无争议。

---

## 5. 三个问题的定位（按发现顺序）

### 5.1 最初 6/6 全 `rc=507035`：`CreateVecIndex` 的 UB 位置坑（已解决）

最原始的包（只补 fix1–fix4）编译安装全绿，但每次运行都是：

```
RUN rc=507035 verify=SKIP mismatches=-1/0
EZ9999: Internal error! ... An error occurs on the device(chipId:5, dieId:0), the serial number is 50,
the error is fftsplus aivector error, core id is 0, error code = 0, dump info: pc start: 0x12c041200000,
current: 0x12c041200504, vec error info: 0x3a00000046, mte error info: 0x878ebde05e, ifu error info: 0x63c16fd604000
```

`current = entry + 0x504` 落在 `ReadTables()`（核的头几条向量指令）上。**单变量实验**
（`#define SS571_SCALAR_IXS 1`，把 `CreateVecIndex(ixs_, 0, L_)` 换成同一个包的标量造表分支，表内容不变）：

| 构建 | `ixs_` 造法 | 6 夹具结果 |
|---|---|---|
| fix1–4 | `CreateVecIndex` | 6/6 `rc=507035`，无 OUTBIN |
| fix1–4 + `SS571_SCALAR_IXS` | 标量 `SetValue` | **6/6 `rc=0`**，进入下一步对拍 |

⇒ RE 的**唯一变量是 `CreateVecIndex` 在这一处的 UB 位置/用法**，与扫描逻辑、dtype、多批全无关。
（与本仓旧账「`CreateVecIndex` API 可用、位置有罪」一致；`Gather`/`GatherMask`/`CompareScalar` 的三种用法
与 8/8 Pass 的 `v344-seggm-grid` 逐字同形，已排除。）
**最小修复建议**：保留包自带的 `SS571_SCALAR_IXS`（一行宏，源码零改动）；若要恢复向量造表，
需先换一个 512 B 对齐、且不落在 UB 尾部的独立槽位再试。

### 5.2 F2：落位序不同（**语义层**，稳定复现）

先用独立 numpy 复算（`cmp571.py`，逐分量 fp32 顺序求和，与题面同算式）分两支语义：

| 复算口径 | 与 p550 | 与 p571 |
|---|---|---|
| `head`：头 = **全局 F 的前 min(c,K) 个**，尾 = `[xbe,n)++[0,xb)` 升序补满 | **0/640（完全一致）** | 20/640 |
| `wrap`：窗口 `[xb,xbe)` 升序 → 尾段 → 头段（v571 NOTES §2 的写法） | 20/640 | **0/640（完全一致）** |

⇒ **两支各自内部自洽、互不相同**：p550（= 判题口径）走 `head`，v571 走 `wrap`。
差异全部落在 row1（j 值）上、且只在 `q10..q19`（即 `b ≥ 1`、窗口不从 0 开始的那些查询）：
20 个元素 = 10 个槽，例：

```
e480 row1 q10 slot0 : p571=542  p550=52
e496 row1 q11 slot0 : p571=606  p550=223
e512 row1 q12 slot0 : p571=676  p550=153
```

row0（查询号）全对，槽数也够，**只是「先扫窗口」还是「先扫全局」导致取到不同的命中点**。
**最小修复建议（语义层，我不改）**：`RunSeg()` 里把「填槽顺序」改成
① 先只数窗口命中数 `c`（计数趟，不写槽）；② 槽的填充顺序改为 `[0,n)` 升序取前 `min(c,K)` 个，
再接着 `[xbe,n) ++ [0,xb)` 升序补满 `K`。即把「窗口优先」换成「全局前 c 个优先」。约 10 行，`RunBlock()` 不受影响
（单批 `xb=0, xbe=n` 时两支恒等，这正是 F1/F3/F4/F5/F6 都没有这个问题、只有 F2 有的原因）。

### 5.3 F6：核尾一条查询的输出**没写出去**（同步/写回层，**非确定**）

现象（同一二进制、同一夹具，反复跑）：

| 构建状态 | F6 结果（每次 1 轮） |
|---|---|
| fix1–4 + `SS571_SCALAR_IXS` | 4/600（q47 的 row1 四槽）、4/600（q55 的 row1 四槽） |
| ＋核尾 `PipeBarrier<PIPE_ALL>()` | 4/600（q47）、4/600（q55）、**PASS** |
| ＋`KERNEL_TYPE_AIV_ONLY`（替代 `MIX_AIV_1_0`） | **PASS**、4/600（q55）、8/600（q47+q55）、**PASS** |
| 最终最简 glue | 8/600（q72 整条查询）、4/600（q72 仅 row0）、**PASS**、4/600（q55）、**PASS** |

**14 次运行：9 次错、5 次 PASS**；错的位置在 `q47 / q55 / q72` 之间变，错的形态是
「1~2 条查询的 row1 四槽」或「整条查询（row0+row1）」。三条独立证据把它钉成**漏写**而非算错：

1. **哨兵实验**：driver 在 `aclrtMalloc` 之后把输出缓冲整块填 `0x7e`，错处的 `got` 原样等于
   `9114861777597660798 = 0x7E7E7E7E7E7E7E7E` ⇒ **这些槽从来没被写过**（不是写成 0）。
2. **不是我的 glue 的锅**：核尾加 `PipeBarrier<PIPE_ALL>()`、把 `MIX_AIV_1_0` 换成 `AIV_ONLY`，**两种都照样丢**。
3. **不是 harness 的锅**：基线臂在同一 driver 上 20 次运行、6 夹具零丢写；p571 的 F1（m=75, n=1024）也从不丢
   —— 丢的永远是「每核最后一条查询」，且只在 F6 这种**每核只 1~2 条查询、内核极短**的形状上出现 ⇒
   核在把标量 GM store 落盘之前就退出了（写回窗口/pipeline 排空问题），v571 全程只用标量 GM 写、
   核尾没有任何 DMA 或同步收尾（v550 核尾有 20 处 `PipeBarrier<PIPE_ALL>()` 且以 DMA 收尾，从不丢）。

**最小修复建议（语义/同步层，我不改）**：把 `o0/o1` 的写端改成 v550/v372 那套「UB 攒批 → `DataCopyPad` 落地」，
或至少在核尾补一次真正的写回排空（`dcci`/`DataCopyPad` 空搬 + 屏障），而不是只加 `PipeBarrier`。

---

## 6. 复现

```powershell
python -X utf8 -B build\_devlab.py ping                      # 401 = cookie 过期，先停
python -X utf8 -B build\_v549ab\lock.py acq                  # 抢占真机锁
python -X utf8 -B build\v571_verify\stage571.py up    p571   # 上传 staged 包（自带 rm 陈旧 chunk + md5 校验）
python -X utf8 -B build\v571_verify\stage571.py boot  p571   # gunzip + 落盘
python -X utf8 -B build\v571_verify\stage571.py build p571   # 独立一次的 build（configure/build/install 三段 rc 在 logs/outer.log）
python -X utf8 -B build\v571_verify\stage571.py poll  p571   # 504 也能收（长命令远端继续跑）
python -X utf8 -B build\v571_verify\stage571.py up    p550   # 基线臂（同一 harness）
python -X utf8 -B build\v571_verify\stage571.py boot  p550
python -X utf8 -B build\v571_verify\stage571.py build p550
python -X utf8 -B build\v571_verify\stage571.py comp  p571   # 编 driver3
python -X utf8 -B build\v571_verify\stage571.py fxup  F1     # 6 个夹具依次上传
python -X utf8 -B build\v571_verify\stage571.py run   p550 F1 2 s1     # 采基线 OUTBIN
python -X utf8 -B build\v571_verify\stage571.py setref F1              # 基线 OUTBIN 转 ref.bin
python -X utf8 -B build\v571_verify\stage571.py run   p571 F1 2 s1     # 目标臂对拍
python -X utf8 -B build\v571_verify\stage571.py get   <远端路径> <本地路径>
python -X utf8 -B build\v571_verify\cmp571.py table          # 六夹具总表
python -X utf8 -B build\v571_verify\cmp571.py diff F2        # 双语义 numpy 复算 + 逐元素差分
python -X utf8 -B build\_v549ab\lock.py rel
```

`run` 每轮都会打印：`=== arm=… kernel_md5=… ===`、`RUN rc/verify/mismatches`、
`MM i=…`（前 10 处不一致）、OUTBIN 落盘 md5。**`rc != 0` 的读数一律作废**（本轮所有 `rc=0` 的读数都同时满足
「kernel md5 = 上传后 md5」与「OUTBIN md5 可复现」两条自检）。
臂切换的实际校验是：`run.sh` 里 `LD_LIBRARY_PATH=$INST/vendors/custom/op_api/lib:$AH/lib64` +
`ASCEND_CUSTOM_OPP_PATH=$INST/vendors/custom`（两臂各自的 `INST`），并用「两臂 OUTBIN 不同且各自等于对应 numpy 语义」验证生效。

> 共享机注意：ubdeep 报告过共享目录 `/workspace/dsh/wr/ab/proj_ub` 被多代理并发踩踏（读到别人的内核 md5）。
> 本报告全程使用**私有远端目录 `/workspace/dsh/wr/v571`**（`p571/`、`p550/`、`fx/`、`out/` 全是本任务独占），
> 且每次 `up` 后都做过 `stat`+`md5sum` 与本地比对、每次 `run` 都回读 kernel md5，故不受该踩踏影响。

---

## 7. 附：本次未做 / 未碰

* 未发判题平台、未 `git add/commit/…`、未改 `ops/radius/v571-scratch-sort/**`（逐文件 md5 见 §1.1）
* 未改 `build/` 下任何既有脚本；新增文件只在 `build/v571_verify/**`
* 未用 `a2_run.sh` 的计时段（其 lib 路径写错，`rc=127` 静默）；未引用任何 TIMING 数字做结论
* 未用 `build/_entrysplit/genfx2.py` 的 golden（坏的），golden 一律取真机基线 OUTBIN
