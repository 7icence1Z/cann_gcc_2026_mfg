# PRETABLE 判决书 —— `v435-pretable`（tiling 尾部发布静态表）**判死**

> **一句话**：`tiling` 那块 GM 在真机 aclnn 路径上**只有 56 B**（`opParaSize = 56`），
> 不是 2048、更不是 8256。patch 的 `raw->GetCapacity() >= packet`（2112 / 8256）**恒假**，
> 而"抬高注册容量"这条路**实测无效** ⇒ **尾部桥不存在**，这条线**不成立**，不再投入。
>
> 证据全部来自本机 devlab 的**真 NPU（910B3）+ 判题同款工具链**，零判题额度，未碰 9502。
> 唯一一次"运行时读数"来自一个**不交付**的探针臂 `v435cap`（= 交付包源码 + 一行 `fprintf`）。

---

## 1 五个问题的答案（按提问顺序）

### Q1. `GetCapacity()` 到底多大？—— **56 B**（实测）

原假设链（我一开始也采信了这条）：`include/register/op_impl_registry.h:96`
`Tiling(TilingKernelFunc, size_t max_tiling_data_size = 2048)` ⇒ 容量 2048。
**这条在 aclnn 自定义算子路径上是错的口径**：容量的真源是**内核侧元数据**，不是 tiling 注册。

实测（`v435cap`，shape = `m=20 K=16 n=2048 D=2 r=2.0`，正是 patch 门控**通过**的形状）：

```
[PRETABLE] cap=56 dsize=48 prefixeq=1 qblk=0x8 n=2048 d=2 k=16
RUN rc=0 SUCCESS verify=PASS mismatches=0/640
```

- `cap=56`：`GetRawTilingData()->GetCapacity()`。
- `dsize=48`：`GetTilingData<RadiusTilingData>()` 里 `SetDataSize(sizeof(T))` 的副作用，符合预期。
- `qblk=0x8`：**没有** `RADIUS_TABLE_PRESENT` 位 ⇒ 发布分支**没进**（capacity < packet）⇒ 核内走原标量路径
  （所以那次 `verify=PASS` 只证明"退回基线语义"，**不证明桥存在**）。

**56 从哪来**：内核安装目录里每个实例的元数据 JSON 直接写着
```
/opParaSize = 56        # ascend910b/radius/Radius_*.json
```
aclnn/Nnopbase 按 `opParaSize` 分配 tiling 缓冲 ⇒ `capacity = 56`。
它跟 `sizeof(RadiusTilingData)=48` 差 8 B（codegen 的固定附加），**与 tiling 注册容量无关**。

⇒ **原来的算术（"packet 2112 / 8256 过不了 2048 默认容量"）方向对、数值错**：
真实上限比 2048 还小 36 倍。

### Q1b. 那"把注册容量抬到 8256"能救吗？—— **不能（已实测）**

我在交付包里**真的加了**这次重注册（`op_host/radius.cpp`，`#if defined(OP_TILING_LIB)`）：
用与 `OP_ADD` 的 `OP_TILING_LIB` 分支同构的写法（`impl.Tiling(func, 8256)` → `implReg(impl)` 提交），
编译通过、安装 `rc=0`，**然后**在同一次真机运行里读到 `cap=56`。
⇒ 重注册要么被 Nnopbase 忽略，要么它根本不读 `OpImplFunctions::max_tiling_data_size`
（`register/op_impl_kernel_registry.h:150` 那个字段）—— 无论哪支，**从包内抬高容量这条路不通**。

### Q2. `base == reinterpret_cast<uint8_t*>(tiling)`（同一块内存前缀）成立吗？—— **成立**

`cap=56 / dsize=48 / prefixeq=1` 三个数一起给出结论：`GetTilingData<T>()` 返回的就是
`raw->GetData()` 的转型（`include/exe_graph/runtime/tiling_context.h`：
`return static_cast<T *>(tiling_data->GetData());`），所以 `prefixeq=1` 是构造性的。
**这条假设本身没问题，是唯一没问题的一条。**

### Q3. 核侧 `GM_ADDR tiling` 与 host blob 是同一块 GM 吗？—— **是，但只有 56 B** ⇒ **桥不存在**

- `GET_TILING_DATA_WITH_STRUCT` 拷 48 B 到栈/UB，这是已知的；
- 关键是**那块 GM 有多大**：等于 `opParaSize = 56`（本次实测，且 host 侧 `cap` 也是 56，两者一致）。
- ⇒ 读 `tiling + 64` 是**越界读**。patch 里那句 `capacity >= packet` 恰好把它挡住了，
  所以**没有任何一例真的越界跑过**（也就没有 RE）；但这也意味着**这个机制在任何形状上都不可能生效**。

**"抬容量会不会反而更贵"这个担心，现在有了确切的量**：本 operator 每核 tiling 传输是 **56 B**。
把它抬到 8256 B 等于每次 launch 多搬 8.2 KB —— 正是 lead 提醒的 c1/c7/c8 反向门风险来源。
只是这条路**根本走不通**，连赌都不用赌。

### Q4. `DataCopy(LocalTensor<float>, GlobalTensor<float>, count)` 的 count 单位 —— **元素**

`count` 是**元素个数**，且 GM 侧要求 32 B 对齐、`count` 需满足 32 B 粒度（float ⇒ 8 的倍数）。
patch 的 `(ntab+7u)&~7u` 已经把它凑到 8 的倍数，`oIXB` 恒 64 B 对齐 ⇒ `ReinterpretCast<float>()`
在**对齐/粒度**上没问题（本仓 `ix.ReinterpretCast<int32_t>()` 在 v431 的 `GatherMask` 里是活代码，
同一族的转型用法已经上过真机）。

**但这条已无意义**：桥不存在，这段 `DataCopy` 永远执行不到。
（顺带记一条给后续：`NRC_GM_PLANE` 在包里恒为 `0`（`radius.cpp:920-921` 只有 `#define ... 0`，
无覆盖）⇒ `oIXB` 槽 8192 B 是**真的预留了**的，越界搬 `(ntab+7)&~7` 项不会踩 `oRAW`。
这个隐患在**别的机制**里仍要注意。）

### Q5. `ntab` 会是奇数吗？—— **会**（`n` 任意），但此处同样已无意义

`ntab = min(n, NB)`，`n=1025/2049/4097` 这类在 29 格门禁里就有。多搬 1–7 项：
- 源侧：host 只按 `((items+7)&~7)*4` 字节 `memcpy`，越出的项在 host 表里是同类值 ⇒ **无未初始化**；
- 目的侧：`ntab ≤ 2048` 且 8 的倍数 ≤ 2048 ⇒ 落在 `oIXB` 槽内（槽 8192 B，`oRAW` 从 `oIXB+8192` 开始）⇒ **不越界**。
结论：**假设安全，但地址为零**。

---

## 2 已经做完、仍然有效的本地门禁（证据留着，包不退）

| 门 | 结果 |
|---|---|
| `python -X utf8 -B build\_suite_vec.py v435-pretable` | **PASS 29/29**（A 列无向量臂 / B 列有，逐字节相同）⇒ **只证"退回基线语义没变"**，对桥零证据（该脚本绕过 `SetTiling`） |
| devlab 真机全量编译（host `cust_optiling` + `cust_opapi` + kernel 两实例） | **`BUILD_RC=0`、`install rc=0`**，`gen rc=0` |
| 内核 `.o` | `Radius_22c53a4a….o` **313568 B** / `Radius_815ed795….o` **313568 B**（两 dtype 实例同尺寸） |
| 真机跑通（控形状，含 patch 门控） | `rc=0 SUCCESS verify=PASS mismatches=0/640`，`kernel_us median=27.420 min=21.840 max=33.360`（n=5，**不构成性能证据**） |
| 容量探针 | `cap=56 dsize=48 prefixeq=1 qblk=0x8` ⇒ **判死的直接读数** |

两条编译期踩过的坑（写进 NOTES 供后来人）：
1. host 侧 codegen 用 **`-std=c++11`** ⇒ `constexpr` 构造函数**不能有函数体**（`StaticOffsets` 第一版因此编译失败），
   改成一次性静态初始化（表落 host `.data`，`memcpy` 源不是栈）。
2. `msopgen gen` 对**已存在的 `-out proj` 目录**返回 `rc=108`（先 `rm -rf proj`）。

---

## 3 要不要复活？—— 只有两条路，且都要先过"反向门"

"host 算好表、device 一次搬"这个**机制**本身没错，错在**载体**：这块 op 的 tiling 只有 56 B，且不可抬高。
可行的载体只有两个，**都要改 ABI，都不是"一行补丁"**：

| 方案 | 怎么做 | 代价（可预判） |
|---|---|---|
| **A. 把表放进 `RadiusTilingData` 结构体本身** | 结构体尾部加 `uint32_t table[2048]`，`opParaSize` 会跟着 `sizeof` 长上去 | ① 每次 launch 的 tiling 传输 56 B → ~8.2 KB（**所有 8 格都付**，正是 c1/c7/c8 反向门的靶子）；② `GET_TILING_DATA_WITH_STRUCT` 会**把整个结构体拷进 UB 栈**（8 KB/核），这是 v435 原本要避免的那笔钱，等额搬回来 |
| **B. 扩 workspace** | `SetWorkspaceSize(8256)` + host 写？**不行**：workspace 在 device，host 无法写入 | **不可行**（除非分两次 launch，语义变了） |

⇒ **建议：这条线就此关闭。** 若哪天要开，必须先回答"8.2 KB 的 每-launch tiling 传输 值不值"，
而那必须先有 `opParaSize` 从 56 抬到 8256 之后 **c1/c7/c8 的干净 A/B 读数**（此刻**没有**任何数据）。
**反证条件（写死）**：c1/c7/c8 任何一格变慢 > 2 µs ⇒ 判负、不发 Judge。
在拿到那个读数之前，任何"表走 tiling"的包**一律不许发**。

## 4 台账

- sid：**「未发」**（本线从未提交 Judge，也未上 9502）
- 所有时间数字：**`[UNVERIFIED]` 或不构成性能证据**；唯一实测面积是"编译/安装 rc、`.o` 字节数、cap/dsize 读数"
- 涉及文件：`ops/radius/v435-pretable/**`（本机包，**不推荐发**）、
  `handoff/ours/inbox/HOST-PRETABLE-DEVLAB.diff`（远端原稿，未采用其"容量 2048 够用"的口径）
