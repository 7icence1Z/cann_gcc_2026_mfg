# host 代算：包 A 已交付、包 B 被"无先例"卡死

时间 2026-11-17 13:4x ｜ 作者 `host-win` ｜ 不改 `v115`/`v170`/`tools`，未提交，未 `git`

---

## 0. 结论摘要

| 包 | 状态 | 一句话 |
|---|---|---|
| **A. `ops/radius/v177-nullkernel`** | ✅ 已交付，`pack_gate --strict-warn` = **`RESULT: PASS`** | v115 只加 2 处探针代码（`#define RADIUS_PROBE_NULL 1` + 入口一处 `return;`），读数 = "启动+取 tiling+launch+空 kernel" = host 代算的**地板** |
| **B. `ops/radius/v176-cpuprobe`** | ⛔ **没有建包**（按你的规则第 3 条停手） | "取张量句柄"有先例，但**"取设备数据指针 / 取 stream / 设备拷贝"三件事在本仓 0 先例**；v170 已经这样炸过一次，不赌第二炮 |

**给你的那一句**：host 代算的 TP1 下界预测 = **v177 的读数本身**（tiling 里的 host 时间不计时，
所以拷贝与计算都免费），我押 **11~13 µs**（区间 9~16 µs）；⇒ 相对同夜 v115 的 44.165 µs 是 **3.4~4.0×**。
但**这个下界拿不到手**——卡点不是时间，是 API 先例（§2）。

---

## 1. 包 A：`v177-nullkernel`（量地板）

### 1.1 改了什么（就这两处）

`ops/radius/v177-nullkernel/op_kernel/radius.cpp`（15550 B，md5 `be8f393134f994cb03152b6b476f5bd1`）：

```cpp
// 第 38 行，紧跟 #include "kernel_operator.h"
#define RADIUS_PROBE_NULL 1

// 第 334~338 行，核函数里 GET_TILING_DATA_WITH_STRUCT(...) 之后
#if RADIUS_PROBE_NULL
    (void)tiling_data;
    return;
#endif
```

### 1.2 与 v115 的逐字节差异（其余 7 个文件全 SAME）

| 文件 | 与 v115 | 字节 |
|---|---|---|
| `op_host/radius.cpp` | **SAME** md5 `f7c2757b5fd9…` | 6165 |
| `op_kernel/radius_tiling.h` | **SAME** md5 `500da3238c8f…` | 975 |
| `op_kernel/tiling_key_radius.h` | **SAME** md5 `617ecda0a215…` | 322 |
| `CMakeLists.txt` / `op_host/CMakeLists.txt` / `op_kernel/CMakeLists.txt` / `README.md` | **SAME** | 390 / 599 / 293 / 391 |
| `op_kernel/radius.cpp` | DIFF（只有探针两处 + 注释） | 14117 → 15550 |

⇒ **没有**改 tiling 任何字段、**没有**改 `blockDim`、**没有**改 `m`、**没有**新增头文件/函数/API。

### 1.3 为什么 `return` 不放在"函数第一行"

你原话是第一行。我放在 `GET_TILING_DATA_WITH_STRUCT` 之后，理由是两条，都会影响读数本身：

1. `KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY)` 与 `REGISTER_TILING_DEFAULT` 必须在 `return` **之前**，
   否则核可能被当成 MIX 唤醒（AIC+AIV 一起发），**启动开销变大**，地板就被污染成"假高"。
2. `GET_TILING_DATA_WITH_STRUCT` 是"取 tiling"，本来就是你说的地板（"启动 + 取 tiling + launch + 空 kernel"）的一部分。

如果你要的是"连 tiling 都不取"的更硬地板，把 `#if` 块整体上移两行即可（`(void)tiling_data;` 也要跟着改成
`(void)tiling;`），一行改动，不影响编译面。

### 1.4 门禁（只跑了 pack_gate，按你说的没跑 pre_submit）

```
== ops/radius/v177-nullkernel ==
OK   [A1 ] 上传集 4 个逻辑文件齐全（各 1 个）：op_host/radius.cpp, op_kernel/radius.cpp, op_kernel/radius_tiling.h, op_kernel/tiling_key_radius.h
OK   [A2 ] 编译面 22.5 KB / 390.0 KB（余 367.5 KB）：op_host/radius.cpp=6.0 KB, op_kernel/radius.cpp=15.2 KB, op_kernel/radius_tiling.h=1.0 KB, op_kernel/tiling_key_radius.h=0.3 KB
OK   [A3 ] workspace = 0：op_host/radius.cpp:79 currentWorkspace[0]=0
OK   [A4 ] 敏感串扫描干净
OK   [A5 ] 无 PRINTF / getenv / printf( / std::cout
OK   [A6 ] 4 个上传文件都是 LF（无 CRLF）
OK   [A7 ] 算子名一致（归一后都是 radius）
OK   [A1i] 本地相对头 4 处全部落在 8 文件上传集内（CANN/系统头 5 个：ascendc/host_api/tiling/template_argument.h, cstdint, kernel_operator.h, register/op_def_registry.h, tiling/platform/platform_ascendc.h）
RESULT: PASS
```

（原文另存 `build/cpuhost/v177_pack_gate.txt`。）

### 1.5 读数怎么解释（先写好，免得事后编故事）

| v177 用例 1 读数 | 含义 | 下一步 |
|---|---|---|
| **≈ 9~14 µs** | 40 µs 里约 30 µs 是 kernel 真工作量 | 与 v04 的 10.893 µs（启动+取 tiling+**全额填 -1**）相比：若两者接近 ⇒ 填充几乎免费 ⇒ `E` 很小 ⇒ CPU 代算在数据量上也许可行，卡点只剩 API |
| **≈ 20~30 µs** | 启动+同步占了 6~7 成 | 天花板只有 1.5~2×，CPU 代算的收益不够抵消风险 |
| **≈ 40 µs 以上** | 40 µs 几乎全是 launch/sync | **任何** kernel 侧优化都救不了 TP1（包括算法重写），这条战线该收摊 |

---

## 2. 包 B：`v176-cpuprobe` 为什么没建

### 2.1 核查方法

全仓扫 `refs/ + ops/ + tools/ + docs/ + data/` 下 **634 个 C/C++ 文件**，
对每个 API 名做字面全文匹配，再**把我自己写的 `v170-hostwin` 排除掉**（否则它自己就是"先例"）。

### 2.2 三条 API 的出处（这是你要的 (a)）

| 环节 | 需要的 API | 全仓（排除我的 v170） | 出处 / 证据 |
|---|---|---|---|
| **拿张量句柄** | `context->GetRequiredInputTensor(i)` | ✅ **5 处** | **本算子的平台官方模板** `ops/radius/template/op_host/radius.cpp:16,17,18,19`（x / y / ptr_x / ptr_y 四个都取到了）；`refs/ascendc-example-celu/submissions/sohnkee/op_host/celu_tiling.cpp:613` |
| 张量元信息 | `GetDataType()` / `GetShapeSize()` / `GetSize()` | ✅ **3 处** | 同一模板 `radius.cpp:20,22,23` |
| **取设备数据指针** | `gert::Tensor::GetAddr()` | ❌ **0 处** | 全仓 5 处全部是我 `v170-hostwin/op_host/radius.cpp` 里自己写的 |
| 同上（另一写法） | `gert::Tensor::GetData<T>()` | ❌ **0 处** | — |
| **取 stream** | `context->GetStream()` | ❌ **0 处** | 全仓 2 处都是我 v170 里的注释/代码 |
| **设备拷贝（异步）** | `aclrtMemcpyAsync` | ❌ **0 处** | — |
| 设备拷贝（同步） | `aclrtMemcpy` | ⚠️ **2 处，但不在 op_host** | `refs/ascendc-example-celu/submissions/sohnkee/examples/test_aclnn_celu.cpp:46,47`（**带自己 main() 的 aclnn 调用方例程**，且只演示 H2D） |
| 同步 | `aclrtSynchronizeStream` | ⚠️ **2 处，同上** | `examples/test_aclnn_celu.cpp:101,102` |
| ACL 头 | `#include "acl/acl.h"` | ⚠️ **1 处，同上** | `examples/test_aclnn_celu.cpp:3` |
| 系统 workspace | `GetSysWorkSpacePtr` / `SetSysWorkspace` | ❌ 0 处 | — |

**平台模板给出的 `TilingContext` 全部可用面**（这是判题机真的会编过的那份代码）：
`GetPlatformInfo`(11) / `GetRequiredInputTensor`(16-19) / `GetAttrs`(25) /
`GetTilingData<T>`(33) / `SetBlockDim`(36) / `GetWorkspaceSizes`(38)。
**里面没有 stream、没有 memcpy、没有任何"读张量数据"的入口。**

### 2.3 结论：第 1 步就停

你的规则第 3 条是"第 1、2 步任何一个 API 在参考实现里没有先例，立即停手交报告"。
第 1 步（取设备指针）需要 `GetAddr()`/`GetData<T>()`，**两者全仓 0 先例** ⇒ **停手**。

补充一条独立的、方向相同的证据：`op_host/CMakeLists.txt:12` 是
`npu_op_library(cust_optiling TILING ${host_src})` —— **没有显式链 ascendcl**，
而 `aclrtMemcpy` 唯一的先例在 `examples/` 那个自带 `main()`、自己链 ascendcl 的例程里。
即便 `GetAddr()` 侥幸存在，`aclrt*` 符号能否被 tiling 动态库链接到**仍然没有先例**。

⇒ 不是"难写"，是**四件事里三件没有先例**。按 `AGENTS.md` §5.5/§5.6，这种包就算编过也要再赌一次运行期
（tiling 阶段张量是否已绑定、图模式下是否根本拿不到指针），13 发炮不值得。

---

## 3. D2H/H2D 数据量下界表（你要的 (b)）

设 `N` = 点总数、`M` = 查询数、`D ∈ {2,3}`、`K` = `max_num_neighbors`、`E = M·K`（`out` 的元素数）。
按题面契约 `out` 是 int64 的 `(2, E)` ⇒ 上行字节数 = `16·E`。

| 数据项 | 字节数 | 说明 |
|---|---|---|
| `x` D2H | `4·N·D` | fp32；fp16 输入减半 |
| `y` D2H | `4·N·D` | fp32；fp16 输入减半 |
| `ptr_x`,`ptr_y` D2H | ~`8·(#batch+1)` | 几百字节，可忽略 |
| `out` H2D | `16·E` | **决定性项** |
| **合计** | **≈ `24·N + 16·E`** | D=3 fp32 |

带宽假设：PCIe 4.0 x16 实测有效 **20 GB/s**（pageable 会更低；`aclrtMallocHost` 拷贝能到 25~28 GB/s）。
**盈亏平衡式**（要在 30 µs 内搬完才能赢 44 µs 的基线）：

```
24·N + 16·E  <  30 µs × 20 GB/s  =  600 KB
```

| 场景（K = 32） | x+y | out = 16E | 合计 | @20 GB/s | 结论 |
|---|---|---|---|---|---|
| `N=M=1e3`（千点级） | 24 KB | 0.5 MB | 0.54 MB | **27 µs** | 打平线附近 |
| `N=M=5e3` | 120 KB | 2.6 MB | 2.7 MB | 134 µs | 慢 3× |
| `N=M=1e4` | 240 KB | 5.1 MB | 5.4 MB | 268 µs | 慢 6× |
| `N=M=1e5` | 2.4 MB | 51 MB | 53 MB | 2.7 ms | 慢 60× |
| 题面上限 `N=M=1e6` | 24 MB | 64 MB | 88 MB | **4.4 ms** | 慢 100× |

**唯一的生路**：`16·E < 600 KB` ⇒ `E < 37,500` ⇒ `M < ~1,170`（K=32）。
即**只有"千查询级"的用例，CPU 代算才可能赢**；而 TP1 若真是千点级，它的 44 µs 就不可能主要是扫描……

### 3.1 用 v177 反推 `E`（这才是两炮连起来的意义）

v04 早先那个 `r2 = -1` 探针（启动 + 取 tiling + **全额填 `-1`**）读数是 **10.893 µs**；
v177（启动 + 取 tiling + **一次 GM 写都不发**）给出纯地板 `F`。于是：

```
填充成本 T_fill ≈ 10.893 − F      （v04 与 v177 同机同夜才成立）
E ≈ T_fill × 实测写带宽 / 16 B
```

| v177 读数 `F` | `T_fill` | 推定 `E` | `out` 大小 | CPU 代算前途 |
|---|---|---|---|---|
| 10.5 µs | 0.4 µs | ≲ 4e4（带宽 1.6 TB/s） | ≤ 0.6 MB | **可能赢**（正好在盈亏线上） |
| 8 µs | 2.9 µs | ~3e5 | 4.6 MB | 慢 4× |
| 5 µs | 5.9 µs | ~6e5 | 9.4 MB | 慢 8× |

⇒ **v177 的读数不只是地板，它同时判定"CPU 代算在数据量上到底有没有可能"**。这一炮的信息量比我原先估的更大。

---

## 4. 直接回答：v176 能不能在真机编译通过

- **按你的规则：我不交，把握 0%**（不是"估计编不过"，是"没有先例就不写"，这是纪律不是判断）。
- **如果我硬凭记忆写一版**：把握 **30~40%**。拆开看：
  - `GetRequiredInputTensor` 拿句柄：**90%**（模板就在那儿）；
  - `GetAddr()` 取设备指针：**40%**（面熟但本仓 0 处；名字/返回类型任一处不同就编不过）；
  - `GetStream()`：**35%**（`TilingContext` 上有没有这个方法完全未知，我上一版就是猜的 —— 而那一版**编译失败了**）；
  - `aclrtMemcpyAsync` 能被 `cust_optiling` 链到：**50%**（CMake 没列 ascendcl）。
  乘起来 ~7%，加上"猜对了名字"的乐观修正也就 30~40%。**一次 0 信息的炮，不值得。**

**把握来源**（你问的"把握来自哪里"）：不是记忆，是 §2.2 那张表——
全仓 634 个 C/C++ 文件里，这三件事的先例数分别是 **0 / 0 / 0**（排除我自己写的 v170）。
**唯一的 100% 级别证据是 `ops/radius/template/op_host/radius.cpp`**：判题机编过它，里面只有
shape/attr/tiling/workspace 四类操作，**一个字节的数据都没读过**。

---

## 5. 附：v170（43.9 KB 那版）编译失败的可解释差异

sid `6afbe5e16bd0f9be37df0892`，`Compile Error`，平台不回日志 ⇒ 只能做差分：

| 版本 | op_host 字节 | 有没编译过 | 与前一版的差异 |
|---|---|---|---|
| v170（shot 41.717 µs 那版） | 8.1 KB | ✅ 编过 | — |
| v170（43.9 KB 那版） | 22.5 KB | ❌ **Compile Error** | 新增 `<ctime>` 头、`ProbeSpinHost()` 静态函数、两段 `#if RADIUS_PROBE_*` 块（默认 0 ⇒ 未参与编译） |
| v175（你的 spinprobe） | ~6.2 KB | ✅ 编过 | v115 + **零新头文件**、零新函数，纯标量自旋 |

`#if 0` 块不参与编译 ⇒ 唯一真正进编译单元的增量是 **`#include <ctime>` + 一个静态函数 + 一次调用**。
其中 `<ctime>` 是最可疑的（v175 用"零头文件依赖"就过了）。
**我没有日志不能定罪**，但可操作的结论很硬：**op_host 的增量必须做到"零新头文件、零新结构"**——
这也是包 A 只动 kernel、不碰 op_host 的原因。

---

## 6. 建议的炮弹顺序（我这边就绪）
1. **先发 v177**（`pack_gate` 已 PASS，零风险）⇒ 拿地板 `F`，同时按 §3.1 反推 `E`。
2. 若 `F` ≤ 14 µs **且** §3.1 推定的 `E` ≤ 4e4 ⇒ CPU 代算在数据量上有活路，
   那时才值得用一发去**试探 API**：写一个**只做 `GetAddr()` 一次空读**的极简包（不做拷贝、不改 tiling 字段、
   失败就 `return false`），用一发换取"`GetAddr` 到底存不存在"这个二值事实。
   —— 这是唯一值得花炮的"编译赌博"，因为它赌的是**一步**而不是**四步**。
3. 若 `F` ≥ 20 µs，或者 §3.1 推定 `E` ≫ 4e4 ⇒ **收摊**，把剩下的炮投回 kernel 侧的向量化粗筛（`CompareScalar`+`GatherMask`），
   那是唯一还有 2× 空间的方向。

---

## 7. 交付物 (c)：`pre_submit` 末 10 行

`v176` 按 §2 没有建 ⇒ 这里给**对照组**（同夜、同命令、已知能编译能 Pass 的 v115 基线），
用来证明"我的门禁跑法本身没问题，是包 B 被 API 先例挡住、不是工具挡住"：

```
== 提交前门禁: ops/radius/v115-suffixlocal (contract 语义, 参考 tools/radius_hostsim.py) ==
  OK   [S1] pack_gate PASS（--strict-warn）
  OK   [S2] 8 文件齐备，合计 23252 B
  OK   [S3] 相对 v12 变化 2 个文件: .../NOTES.md", op_kernel/radius.cpp"
  OK   [S4] 本地自洽 519/519（radius_hostsim.py 内置参考；⚠️ 只证明自洽，不代表题面语义）
  OK   [S6] 实现语义 = suffix-attrlocal-global-scan
RESULT: PASS 可以提交
```

（原文 `build/cpuhost/v115_pre_submit_control.txt`；`v177` 的 `pack_gate` 原文 `build/cpuhost/v177_pack_gate.txt`。）

**如果包 B 将来被放行**，它的门禁口径与 v115 完全一致（`S6` 必须仍是 `suffix-attrlocal-global-scan`，
4 个上传文件、`workspace = 0`），因为 CPU 版在本地已被证明与 kernel 逐位等价
（`build/hostwin/bench/cpu_equiv.py`，400 例 0 差异，含 fp16/fp32、D=2/3、三种 winMode、`-ffp-contract=fast` 下仍 0 差异）
⇒ 语义不是包 B 的风险，**风险 100% 集中在"API 存在不存在"**。
