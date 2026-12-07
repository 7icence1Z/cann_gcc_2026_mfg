# `v572-scratch-floor` 真机验收报告（编译 / 对拍 / 性能）

> 验收人：`v572verify`（本机 Windows 侧脚本 + devlab 真机 `910B3` / CANN `9.2.1` / `bisheng` 全量编译）
> 被测对象：`ops/radius/v572-scratch-floor/`（**逐字节未改**，402 行内核）
> 私有远端树：`/workspace/dsh/wr/v572/{p572,p572f,p572g,p550}`（**与 `ab/proj_ub` 无关，不存在踩踏**，见 §2.0）
> 本报告新增文件全部在 `build/v572_verify/**`；`ops/radius/**` 一个字节未动。

## 0. 总结论（一句话）

**不可上台**：原包在真机上**编译不过**（2 处：`DataCopyPadParams` 不是 CANN 类型；`Align32` 缺 `__aicore__` ⇒ 链接失败）；打上 2 处**纯编译层**补丁后能编能装，但内核在**单批最简单的用例上算错且每次跑结果都不一样**（同一输入三次 56/51/24 个元素错），并且 **`n` 不是 64 的倍数时直接运行时崩**（`rc=507035`）⇒ 结构与语义两条都没站住，**"结构税归零"这件事无从谈起**（性能未测，理由见 §3）。

---

## 1. ① 编译

### 1.1 原包 `p572`：**CE**（真机 `bisheng`，非 hostsim）

| 项 | 读数 |
|---|---|
| `BUILD_RC` | **1** |
| install `rc` | **未产生**（`libcust_opapi.so` 没生成 ⇒ install 树缺 `op_api/lib`） |
| `.o` 字节 | 内核 `.o` **不存在**；`op_host/radius.cpp.o` 未产出到可用状态 |
| 内核源码 md5 | `093af35e6db3ee3d21b4656de333d0b2`（17186 B） |

**第一条真错误（逐字，`op_kernel/radius.cpp:163:9`；`:189:13` 为同一处的第二实例）**：

```
/workspace/dsh/wr/v572/p572/proj/op_kernel/radius.cpp:163:9: error: no matching function for call to 'DataCopyPad'
```

编译器附注（逐字关键行）：`could not match 'DataCopyPadExtParams<T>' against 'AscendC::DataCopyPadParams'`。

**分类：内核编译 / API 签名层。** 根因：包里自造了 `DataCopyPadParams`（`op_kernel/radius.cpp:162`、`:188` 两处
`DataCopyPadParams pad{true, 0, 0, 0};`），CANN 里真名是 `DataCopyPadExtParams<T>`（基线 `v550-seghalf` 用的就是这个拼写，真机跑过）。
其后所有 `ld.lld: cannot open …_0.o` 都是**连锁**（内核 `.o` 根本没生成），**不可引用**。

⚠️ 包内 `NOTES.md` 写「`chk_compile.py` rc=0」——**这个闸门是假绿**：那是 hostsim/shim 下的编译，
从不编设备段、也不做 `LINKRELOCATE`，所以两个真错误它都看不见。**不能作为"真机编过"的证据。**

### 1.2 修复副本 `p572f`：编译/安装全绿（**仅供对拍，不是被测包**）

为把"结构值不值得"这条问句做完，另建 `build/v572_verify/pkg572f/`，只做 **2 处纯机械的编译层补丁**，语义一行未改：

| # | 文件 | 改动 | 为什么算"构建层" |
|---|---|---|---|
| 1 | `op_kernel/radius.cpp:162`、`:188` | `DataCopyPadParams` → `DataCopyPadExtParams<DT_X>`（初值仍 `{true,0,0,0}`） | 类型名的**拼写**错误；CANN 无此类型，改名字不改语义。md5 `76f08e8cb9818ec376149161dccac3c6`（17204 B） |
| 2 | `op_kernel/radius_tiling.h` | `inline uint32_t Align32` → `__aicore__ inline uint32_t Align32`，并加 `#ifndef __aicore__ / #define __aicore__ / #endif` 守卫 | 设备端被调函数缺 `__aicore__` ⇒ 不进内联、无设备体 ⇒ `ld.lld: undefined symbol`。守卫只为 `op_host/radius.cpp`（它 `#include "../op_kernel/radius_tiling.h"`，L16，而 host 工具链里没有 `__aicore__`；**设备 TU 里这个守卫不生效**，见 §1.3 反证）。md5 `713a0909d6185e431fc82bb9a02e1f21`（4131 B） |

只加补丁 1 时**仍有第二个真错误**（逐字）：

```
ld.lld: error: undefined symbol: radius_plan::Align32(unsigned int)
```
（`CompileStage.LINKRELOCATE`）⇒ 补丁 2 之后才通。

| 项 | `p572f`（修复副本） | `p550`（基线臂） |
|---|---|---|
| configure `rc` / `BUILD_RC` / install `rc` | `0 / 0 / 0`，`SUCCESS` | `0 / 0 / 0`，`SUCCESS` |
| 内核 `.o`（每 tiling key 一份，共 2 个 dtype key） | **22 696 B**（`Radius_815ed795…o`、`Radius_22c53a4a…o`） | **461 112 B** |
| host `radius.cpp.o` | 504 000 B | 501 408 B |
| 安装产物 | `libcust_opapi.so` + `aclnn_radius.h` ✓ | 同左 ✓ |
| 内核源码 md5 | `76f08e8cb9818ec376149161dccac3c6` | `1f13c83ed2bda18bb725166ad6e406e2` |

⇒ 体积上 `p572f` 内核 `.o` 比基线 **−95.1%**（22.7 KB vs 461 KB），**这条是真的**；但它换来的错误见 §2。

### 1.3 自证：补丁没改设备端语义（`p572g` 反证）

我的补丁 2 用了 `#ifndef __aicore__` 守卫，而 `__aicore__` 在设备端是**编译器预定义宏/关键字**（全 CANN 头里只有
`pto/common/cpu_stub.hpp` 定义它，`grep -rln define.__aicore__ …/include` 唯一命中）⇒ 必须排除
「守卫把设备 TU 里所有 `__aicore__` 抹成空、于是计算结果是我的锅」。

反证实验 `p572g` = 补丁 1 + 补丁 2′（`static __attribute__((always_inline)) inline uint32_t Align32`，**完全不碰 `__aicore__`**）：

```
ld.lld: error: undefined symbol: radius_plan::Align32(unsigned int)
```

**与补丁 2 之前一字不差**（`Radius_22c53a4a…` / `Radius_815ed795…` 两个 key 都报）。既然
「`Align32` 不带真实 `__aicore__`」必然产生这个链接错误，而 `p572f` **没有**这个错误 ⇒
`p572f` 里 `__aicore__` 展开成了真属性 ⇒ **守卫在设备 TU 没有生效、设备端语义未被我的补丁动过**。
⇒ §2 的错结果属于这个包本身，不是修补引入的。（`p572g` 保留在 `build/v572_verify/pkg572g/` 作证据。）

---

## 2. ② 语义对拍（核心）

### 2.0 出处纪律（先自证没踩别人的树）

- 三臂各自一棵**私有**树 `…/wr/v572/<arm>/proj`，上传后逐个文件核 md5（7 个源文件 `ALL FILE md5 OK`），
  编译报错路径也在 `…/wr/v572/<arm>/proj/…` 内 ⇒ 编的就是我这份源码。
- 驱动器把**实际加载的 `.so`** 打进日志（`/proc/self/maps` 取映射路径，不信 `dladdr`——`&aclnnRadius` 在 aarch64 上是 PLT 桩，
  会谎报成可执行文件自己）：
  ```
  LIB aclnnRadius from /workspace/dsh/wr/v572/p550 /install/vendors/custom/op_api/lib/libcust_opapi.so
  LIB aclnnRadius from /workspace/dsh/wr/v572/p572f/install/vendors/custom/op_api/lib/libcust_opapi.so
  ```
- 工具：`build/v572_verify/driver3.cpp`（md5 `c1c82eb9a04ad6f30a2ebc7ef4e82ed1`），7 字段 `meta.txt` + OUTBIN 落盘 + 逐槽比对。
- 基准 `ref.bin` 由冻结 oracle（`tools/radius_ref.py` 的 `wrap-attr-global-scan-beyondclamp` 格）生成；
  `build/v572_verify/probe.py` 用 numpy 按 **float32 同结合序**独立复算过一遍：**oracle 与独立复算在 F1 上逐槽一致（69/69 命中、0/75 查询分歧）**
  ⇒ 对拍基准不是"我说了算"。

### 2.1 十格对拍表（`rc` / 判定 / 失配数 / OUTBIN md5 / 首差槽）

| 格 | 形状 (m,K,n,D,dtype,bx/by) | `p550` 基线 | `p572f` 修复副本 | 首差槽（`p572f`） |
|---|---|---|---|---|
| F1 | 75,8,1024,**3**,fp32,1/1 | **PASS 0/1200**（3 次 md5 全同 `f850f1c6…`） | **FAIL 56/1200**（重跑 51、24） | q=1 slot0 row0：`got=-1 want=1` |
| F2 | 20,16,1024,2,fp32,**2/2** | FAIL 10/640 ⚠️ | PASS 0/640 | — |
| F3 | 20,16,256,2,fp16,1/**2** | PASS 0/640 | PASS 0/640 | — |
| F4 | 75,32,1024,3,fp16,1/1 | PASS 0/4800 | PASS 0/4800 | — |
| F5 | 200,64,**4096**,2,fp32,1/1 | PASS 0/25600 | PASS 0/25600 → **重跑 FAIL 5/25600** | 重跑才出现 |
| F6 | 200,64,2048,3,fp16,1/1 | PASS 0/25600 | PASS 0/25600 | — |
| F7 | 75,8,**1025**,3,fp32,1/1 | PASS 0/1200 | **rc=507035（运行时崩）** | 无数值 |
| F8 | 75,8,**4097**,3,fp32,1/1 | PASS 0/1200 | **rc=507035** | 无数值 |
| F9 | 20,16,1024,2,fp32,**2/2**（稠密，`full_q=20`） | FAIL 144/640 ⚠️ | PASS 0/640 | — |
| F10 | F2 + `ignore_same_index=1` | FAIL 10/640 ⚠️ | PASS 0/640 | — |

⚠️ **F2/F9/F10 的"FAIL"是基线 vs 本地 oracle 的分歧，不是基线坏了**：这三格都是**多批**（`bx=2,by=2`），
而本地 oracle 的 `beyondclamp` 格对多批只是**猜想**（判题机上 `c2/c8` 是 `v373` 血统 8/8 Pass 过的，站在 `p550` 一边）
⇒ 这三行**不能**算 `p572f` 的加分项，只能记作"多批语义本地仍有分歧"。

### 2.2 致命发现之一：**同一输入重跑，输出会变**（竞态）

| 臂 | F1 三次（同 fixture、同 meta、同 reps） | OUTBIN md5 |
|---|---|---|
| `p550` | 0 / 0 / 0 mismatch | `f850f1c633b09f2b1ba25b97173a571a`（三次同一个） |
| `p572f` | **56 / 51 / 24 mismatch** | `2a3b56f9…` / `8f05c353…` / 另一次 |

`F5` 也复现：第一次 0/25600（记成 PASS），重跑 **5/25600**（FAIL）。
⇒ **"某格 PASS" 不构成 `p572f` 正确的证据**；它只是这一次抽到的位。

### 2.3 错在哪：不是数值边缘，是命中集本身

`build/v572_verify/probe.py F1`（float32 真值独立复算）读数：

```
[p550 ] 与 float32 真值不同的查询数 = 0/75    {}
[p572f] 与 float32 真值不同的查询数 = 22/75   {'missing': 7, 'extra': 14, 'same_count_diff': 1}
阈值边缘量级：min(|d2-r2|) 前 5 = 3.37e-05 …   (我建 fixture 时保证的最小裕度)
  d2(y[1], x[216]) = 0.00322661  r2 = 0.00371184  Δ = -4.85e-04  → 真命中，p572f 漏了
  d2(y[6], x[714]) = 0.361810    r2 = 0.00371184  Δ = +3.58e-01  → 半径外 100 倍，p572f 却报成命中
```

- **漏**与**溢**同时存在，且溢出的点 `d2` 比 `r2` 大 **两个数量级** ⇒ 与 `<=` / `<`、累加结合序、fp16 舍入这类**数值边缘**无关
  （最近边缘量级 `|d2-r2| = 3.4e-05`，比 float32 ulp 大 3 个数量级）。
- 唯一能同时产生"漏真命中 + 报半径外的假命中 + 每次跑不一样"的机制是**位压缩掩码被非同步读到**：
  `op_kernel/radius.cpp:229-230`
  ```
  CompareScalar(msk_, d2, r2, CMPMODE::LE, av);
  PipeBarrier<PIPE_ALL>();
  ```
  之后 `ScanChunk` 用**标量** `mw_.GetValue(w)`（`:240`）去读这张由**向量**写出的掩码。
  `PipeBarrier` 不保证 V→S 的数据可见性，正确写法是 `SetFlag<HardEvent::V_S>` / `WaitFlag` 成对事件
  ⇒ 读到上一轮/写了一半的位 = 假命中（上一轮邻域的点）与漏命中（这一轮还没写），且随执行时序变化
  ⇒ 恰好解释 §2.2 的 56/51/24。（这是**最可能**的机制，标记为推断；反证条件见 §4。）

### 2.4 致命发现之二：`n` 不是 64 的倍数就崩（`rc=507035`）

`op_kernel/radius_tiling.h::PickCp`：

```
cp = (cp / kCh) * kCh;          // 64 对齐
if (cp < kCh) cp = kCh;
if (n != 0u && cp > n) cp = n;  // ← 这一行把对齐又破掉了
```

`n=1025 / 4097` 时 `cp = n`（不是 64 的倍数）⇒ `soa_[d*cp + off]` 的**平面基址**变成 `1025*4 = 4100 B`，
不再 32 B 对齐 ⇒ 向量原语（`Adds/Mul/Add/Gather`）落在非对齐 UB 地址 ⇒ **`rc=507035`**（历史台账里 UB 对齐/越界类的运行时错误码）。
**所有通过的对拍格都恰好 `n ≡ 0 (mod 64)`**（256/1024/2048/4096），一旦 `n=1025/4097` 立刻崩 ⇒ 这是形状门，不是概率。

---

## 3. ③ 性能：**未测**（按约定「② 不全绿就不做」）

- `p572f` 的输出**不可靠**（§2.2 同输入三次三样），任何计时都只是"某个错误实现的耗时"，不能当读数；
  原包 `p572` 更是没有安装树（CE），**根本跑不起来**（顺带记录：`run.sh` 在安装树缺失时会退回到别的库并照样打印 `verify=PASS`
  ——这正是"假绿"，我已把它标成 `!! arm=… install 树缺 op_api/lib` 告警）。
- 因此本报告**不给** `v550` vs `v572` 的 `best-of-3 min` 表，也**不给** `n=1025/4097` 的"时间随 n 走平"读数
  （`n=1025/4097` 在 `p572f` 上是 `rc=507035`，只有基线有读数 ⇒ 没有 A/B 可做）。
- 唯一能说的一句结构侧事实：内核 `.o` **22 696 B vs 461 112 B（−95.1%）**，"每核无条件标量循环"确实被删掉了
  ——但**语义清零**的代价（§2.3 + §2.4）远大于任何 10~19 µs。

---

## 4. 判决与反证条件

**判决：`v572-scratch-floor` 不可上台（有 bug + CE）。**

1. **CE（原包，真机）**：`no matching function for call to 'DataCopyPad'`（自造类型 `DataCopyPadParams`）⇒ 内核编译/API 签名层；
   其后 `undefined symbol: radius_plan::Align32(unsigned int)` ⇒ 链接层（缺 `__aicore__`）。
   两处都是**自己发明的 API/签名**，不是环境问题；包内 `chk_compile.py rc=0` 是**假闸门**（hostsim 不编设备段）。
2. **语义（修复副本）**：F1 单批最简单格 **22/75 查询算错**（7 漏 / 14 溢，溢出的点 `d2` 超半径 100 倍），
   且**同一输入重跑结果不同**（56/51/24）⇒ 竞态级缺陷，不是精度边缘。
3. **形状门（修复副本）**：`n=1025 / 4097` ⇒ `rc=507035`（`PickCp` 里 `cp = n` 破坏 64 对齐）。
4. **"结构税归零"**：不成立/无法归因。体积税确实被删掉了（−95.1% `.o`），但换来的实现算错且会崩；
   而"每核必执行的 2×min(2048,n) 次 `SetValue` 没了"这条主张，**在这个包上没有可用的性能证据**。

**反证条件（谁能推翻我）**：
- ① 若有人说原包能编过：给我那个真机 `bisheng` 的 `BUILD_RC=0` + 内核 `.o` 存在 + 该 `.o` 的 md5。
- ② 若有人说 §2.3 是数值边缘：把 `d2(y[6],x[714]) = 0.362` 与 `r2 = 0.0037` 这两个数用任何舍入口径对上。
- ③ 若有人说 §2.2 是驱动器问题：同一驱动器下 `p550` 三次 OUTBIN **md5 完全相同**（`f850f1c6…`）就是对照。
- ④ 若有人说 §2.4 不是对齐：把 `n=1025` 的 `rc=507035` 消掉且不碰 `PickCp` 的 `cp = n` 那一行。

---

## 附：本次新增/改动的文件（全部在允许区）

| 文件 | 作用 |
|---|---|
| `build/v572_verify/stage572.py` | 上传/编译/对拍/性能驱动器（`up/boot/comp/pair/run/perf/fxup/get/sh`） |
| `build/v572_verify/driver3.cpp` | 逐槽对拍 + OUTBIN + 计时驱动器（`/proc/self/maps` 打印真实加载的 `.so`） |
| `build/v572_verify/mkfx.py`、`mkfx_probe.py`、`fx/**` | 10 个正格 + 5 个探针格的 fixture 与 `ref.bin` |
| `build/v572_verify/probe.py`、`diag.py` | 用 float32 真值独立复算 + 逐槽诊断 |
| `build/v572_verify/pkg572/`、`pkg572f/` | 原包逐字节副本；2 处**编译层**补丁的对拍副本 |
| `build/v572_verify/pkg572g/`、`mkpkg_g.py` | §1.3 反证副本（补丁 2 换成 `static always_inline`，不做 `__aicore__` 宏守卫） |
| `build/v572_verify/out/*.bin` | 两臂 OUTBIN（判据留档） |
