# v2175-c6-bisect-s6 —— 阶段 1-5 / 阶段 6 二分（c6 `ACL error 507015`）

## 1. 血统

| 文件 | md5 | 相对父包 |
|---|---|---|
| `op_kernel/radius.cpp` | `f2cc055057afa686f012cfc6797379a2` | 父包 `v2173-c6-bisect` 为 `4fdbbaff301f32d0e4f8e105ebc8af7f`，**只加一段**（见 §2） |
| `op_host/radius.cpp` | `fb8dd3c10cf28c162c97ebcad409ef87` | 与 `v2173` **逐字节相同** |
| `op_kernel/tiling_key_radius.h` | `afada4ae46bf3485043760dd0bd40bde` | 与 `v2173` **逐字节相同** |
| `op_kernel/radius_tiling.h` | `1036a15004028cf2b3069319c56a7618` | 与 `v2173` **逐字节相同** |

血统链：`v2157-c6-csr-optc`（T50 判题 8/8 Pass，c6 = `193.617 µs`）
→ `v2166-c6-csr-kw`（T51 c6 RE）→ `v2172-c6-csr-kw-fix`（T53 c6 RE）
→ `v2173-c6-bisect`（T55 c6 RE，`RadiusRow64Out` 内 `DataCopyPad` 全删、纯标量）
→ **本包 `v2175-c6-bisect-s6`**。

体积：整包 **363 550 B**（< 390 000 B），`op_kernel/radius.cpp` 328 626 B，LF-only（`\r\n` = 0，控制字符 = 0）。

## 2. 唯一变量（具体到文件与行）

`op_kernel/radius.cpp` 第 **5280–5295** 行（父包 `v2173` 的同位置是 L5279 的空行 / 阶段 6 表头注释）：

```cpp
    syncAll();                                   // #4
    //  ... 一段说明性注释（不影响代码）...
    if (kW) { return true; }                     // ← L5295，本包唯一新增可执行语句
    // ================= 阶段 6：... =============
    DataCopyPad(u.dd, gCN[(uint32_t)q0], {1u, (uint32_t)(nq * 4), 0u, 0u, 0u}, padF);
```

即：`kW`（`(a.k & 7) != 0`，L4013）为真时，阶段 5 结束后（`syncAll()` #4 之后）直接 `return true`，
**阶段 6 整段不执行**。除此之外 **零改动**：没有改 `RadiusRow64Out`、没有改任何 `DataCopyPad`、
没有改 host、没有改 tiling key。

`kW` 由 `a.k` 决定 ⇒ 40 个核取值**逐位相同** ⇒ 不存在"部分核提前返回把别的核卡在 `SyncAll` 上"
的死锁面；`syncAll` 只出现在本闸之前，返回路径上不再有任何跨核同步。

## 3. 为什么不是已封方向

- 不是 `blockDim` / 核数（`op_host` 一字未改，L112–152 的 `blockDim = min(AIV, m)` 与 `wide_axis` 钳位照旧）；
- 不是 kernel 类型（`tiling_key_radius.h` 一字未改，`ASCENDC_TPL_KERNEL_TYPE_SEL` 未加）；
- 不是写端"攒批 / 窗口 / 预填"那一族（AGENTS §0.5 第 4 条）——本包不改任何落盘机制，
  它只是把**已经存在的两段**（阶段 1-5、阶段 6）切开；
- 不是 §0.5 已闭的造表向量化 / 屏障换原语 / 依赖深度 / 空间索引三种具体实现。

## 4. 预登记判据（发炮前写死）

平台读数只有三种结局，判读规则**先写死**：

| 结局 | 判读 | 下一步 |
|---|---|---|
| c6 仍 `Runtime Error (ACL error 507015)`，c1-c5 Pass | **507015 在阶段 1-5**（含阶段 4/5 的排序臂、标量 `RadiusCsrCid` 查询路径、`!myf` 浮点写游标路径），与阶段 6 的 `Gather`/`Cast`/`RadiusRow64Out` 无关 | 在阶段 1-5 内部再做二分：优先把 `spOK`/`qsArm` 整段关掉（`bool spOK = false; bool qsArm = false;`） |
| c6 变 `Wrong Answer`（不再 RE） | **507015 在阶段 6** | 只查阶段 6：`Gather(u.ppy,u.dd,rOffU,tb*4,totN)` 的基址/偏移、`DataCopyPad(u.dd,gCN[q0],nq*4)`、`vecOut0` 的 id 口径向量链 |
| c6 Pass | 阶段 6 就是 c6 唯一的 RE 源，且 `o0` 面可以整段跳过 | 立刻改成"把阶段 6 换成 `RadiusRow64Out` 之外的等价实现"并复测 |

**辅助判据（防假阴性）**：本包对 `!kW` 是恒等变换 ⇒ c1/c4/c5 的 µs 必须与 T53/T55 的 `v2172`/`v2173`
读数在噪声内（c1 ±0.05 / c4/c5 ±2 µs 量级）。若 c1/c4/c5 任何一格变化超过该噪声，说明本次编译
或平台窗口异常，c6 的读数**不得**用于判读。

**预登记反证条件**：若 c6 既不 RE、也不 WA，而是 `Skipped`（被前面的格中断），本包判读无效，
必须重发或改为单格探针。

## 5. 预期收益

**零性能收益、零回归**。本包是诊断炮：

- `!kW` 五格：逐字节相同 ⇒ 预期 Δ = 0（只承担一次编译与一次窗口抖动风险）；
- `kW` 的 c6：阶段 6（每批 `Gather`×2 / `Adds` / `Sub` / `Adds` / `Maxs` / `Mins` / `Muls` / `Sub` /
  `Cast` + `RadiusRow64Out` 或 `DataCopyPad`）被整段跳过 ⇒ 会**变快**，但输出 `o0` 面未写 ⇒ 若命中
  判题比对就会 WA。**不要把这个变快当成性能读数**（AGENTS §5 第 6 条：一个 WA/RE 的时间不是速度数据点）。

## 6. 本地验证

- 纯编译层：`op_kernel/radius.cpp` 的插入点是**同一个函数体内的一条 `if`**，`kW` 是函数内已有的
  `const bool`，`return true` 与函数其它 5 处成功返回同型 ⇒ 无新符号、无新 API、无新头文件。
- 语义层：`!kW` 分支逐字节相同；`kW` 分支被 `return true` 截断，不存在"半写"的两个核互相踩
  的可能（每核写的是自己的行区间，且阶段 6 只写 `o0` 面）。
- 本地 40 线程模型（`build/v2173_verify.py`）对 `kW` 会报 `o0` 面不一致 —— 这是**预期**的，
  不是回归：本包本来就不承诺 `kW` 的语义，只承诺可判读。
- ⚠️ 本机无 NPU / 无 CANN ⇒ 一切性能与真机行为标 `[UNVERIFIED]`，只有判题机读数算 `[REAL PLATFORM]`。

## 7. 发炮状态

**未发。** 本包只登记 sid 为空；发炮由 lead 决定，`NOTES.md` 里不得借用他人 sid。
