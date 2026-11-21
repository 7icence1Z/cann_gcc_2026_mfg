# v435-pretable —— 静态表走 tiling 尾部（**已判死：容量只有 56 B，桥不存在**）

> ## ⛔ 结论先行：**这个包不要发**
> 真机 aclnn 路径上 `GetRawTilingData()->GetCapacity()` = **56 B**（`opParaSize = 56`），
> 而发布 payload 至少 2112 B ⇒ patch 的 `capacity >= packet` **恒假** ⇒
> **每一例都静默 fallback、机制一次都不会生效**；而"抬高注册容量"**实测无效**（已加、已编、已读回：仍是 56）。
> 完整证据链与复活条件：[`handoff/ours/inbox/PRETABLE_VERDICT.md`](../../../handoff/ours/inbox/PRETABLE_VERDICT.md)。
> 本包保留的唯一价值 = **把这条线判死的可复现证据**（编译全绿 + 真机读数 + 29/29 语义门禁）。

## §1 血统与 md5

基线 = [`v431-pairnb`](../v431-pairnb/)（当前最好的一发，均分 22.11），**整目录复制**后只改 3 个文件。
v431 / v373 **一个字节未动**。

| 文件 | v431 md5 | v435 md5 | 变 |
|---|---|---|---|
| `CMakeLists.txt` | `4B962BF68579A72538511404C5EE7EBF` | 同 | — |
| `README.md` | `387E25EB5C6D389BA7B5067A9B3574E1` | 同 | — |
| `op_host/CMakeLists.txt` | `8FE847F485347A13C04F6FACA721C014` | 同 | — |
| `op_kernel/CMakeLists.txt` | `A24F638F4D4A7BCC75A0C6B287D9DC67` | 同 | — |
| `op_kernel/tiling_key_radius.h` | `617ECDA0A215F355F7493123EB2FEFC3` | 同 | — |
| `op_host/radius.cpp` | `8C80F94C845FDD5418C2F08B4BF946E2` | **`4503F5C65A82174CA34E793A50D1C31A`** | 改 |
| `op_kernel/radius.cpp` | `B2ED181809CB6FFA6BFA5B7D41289903` | **`A12513AFEA27E7C2290BBFE871467ED2`** | 改 |
| `op_kernel/radius_tiling.h` | `1036A15004028CF2B3069319C56A7618` | **`BF44DE0D7E88D5FD2203C0A81A9B5FCA`** | 改 |

## §2 唯一变量（一处机制，四处落点 + 一处"必须一起改"的容量注册）

**机制**：把 `i*(DD*4)` 这张字节偏移表从"每核 2048/512 次标量 `SetValue`"改成
"host 用编译期常量算好 → 写进 tiling blob 尾部 → 核内一次 `DataCopy`"。

| # | 文件:行 | 内容 |
|---|---|---|
| 1 | `op_kernel/radius_tiling.h:10-11` | `RADIUS_TABLE_GM_OFFSET=64u`、`RADIUS_TABLE_PRESENT=0x80000000u` |
| 2 | `op_kernel/radius_tiling.h:37` | `static_assert(sizeof(RadiusTilingData)==48)`（**标量 ABI 不许变**） |
| 3 | `op_host/radius.cpp:23-34` | `StaticOffsets` 两张 2048×`uint32_t` 表 + `RADIUS_TABLE_CAPACITY=8256` |
| 4 | `op_host/radius.cpp:126-151` | 门控 + `memcpy` 到 `base+64` + `SetDataSize(packet)` + `qblk |= PRESENT` |
| 5 | `op_kernel/radius.cpp:119-121` | `args_.indexTableBytes`（默认 `nullptr` = 原路径） |
| 6 | `op_kernel/radius.cpp:1077-1090` | `DataCopy(ix.ReinterpretCast<float>(), table[0], (ntab+7u)&~7u)`，否则原标量循环 |
| 7 | `op_kernel/radius.cpp:1419` / `1467-1469` / `1640` | `SetTiling(td, tiling)` 里置表指针 + 清 `PRESENT` 位；`Process()` 传 `tiling` |
| 8 | `op_host/radius.cpp:212-229` | `#if defined(OP_TILING_LIB)` 重注册 `impl.Tiling(TilingFunc, 8256)` |

**为什么第 8 条算"同一个变量、不可拆"**：没有它，`packet(2112/8256) > capacity` 恒成立，
第 4 条永远进不去 ⇒ 整包变成 no-op（**实测正是如此**：容量不是 2048，也不是可抬的，是**写死的 56**）。

## §3 本地门禁（全部通过，但**恰好证明了这条线无意义**）

| 门 | 结果 |
|---|---|
| `python -X utf8 -B build\_suite_vec.py v435-pretable` | **PASS 29/29**（无向量臂列 vs 有向量臂列逐字节相同） |
| devlab 真机全量编译 `msopgen gen` + `build.sh` + install | **`gen rc=0` / `BUILD_RC=0` / `install rc=0`** |
| 内核 `.o`（两 dtype 实例） | `Radius_22c53a4a….o` **313568 B**、`Radius_815ed795….o` **313568 B** |
| 真机跑控形状（`m=20 K=16 n=2048 D=2 r=2.0`，patch 门控通过） | `rc=0 SUCCESS verify=PASS mismatches=0/640`（**退回基线语义，非机制生效**） |
| 容量探针 `v435cap`（同源码 + 一行 `fprintf`，**不交付**） | **`cap=56 dsize=48 prefixeq=1 qblk=0x8`** ⇒ `PRESENT` 位没置起来 ⇒ **判死** |

`kernel_us median=27.420 / min=21.840 / max=33.360`（n=5）**不构成性能证据**，且此时机制根本没触发。

## §4 预期增益与判据（**按 lead 2026-11-21 10:00 的算术口径重写**）

**算术**：`d(score)/d(ln t) = −2.466·score²/100`；单格要 +0.5 均分必须把该格 `t` 降 ≥1.5×。
若本机制每格省 `S` µs：**S=2 ⇒ 均分 +1.0；S=4 ⇒ +2.4；S=8 ⇒ +7.3**（按 v431 µs 与
`tbest=[6.893,4.673,35.377,103.879,88.281,58.321,6.83,5.013]` 现算，基均分 22.10）。
逐格 Δ：`c1 +2.38/c2 +2.38/c3 +0.82/c4 +0.01/c5 +0.01/c6 +0.02/c7 +0.82/c8 +1.71`（S=2）。

**但这些数字现在全是 `[UNVERIFIED]` 且不可达**：机制不生效 ⇒ 所有 `S = 0`。
预算里还请注意 lead 的两条修正：`ntab = min(NB, n)`，**c6 走 `NB=512`**（表最多 512 项），
`c3/c4/c5` 才是 2048 项；`c2`（`RadiusScanQuery`）与 `c8`（多批 `by>1`）**不造表** ⇒ 对它们本来就是 no-op。

**判据（若将来换载体复活，必须逐条满足）**
1. **先证 payload 真到了 device**：隔离读回（首/中/末字 + `N256→1025→2048` + 奇数尾 + D2/D3 + 双 dtype）+
   **一条 no-copy 对照臂**；读回失败 ⇒ **停，不进 A/B**。
2. **keep 门**：预热跨度与 fresh 端到端**都**要 ≥2 µs 中位改善，4/5 配对同向，no-copy 对照 ±1 µs 内，
   输出逐字节不变。
3. **🔴 反向门（本线特有，必须写）**：`c1/c7/c8` 里任何一格 **变慢 > 2 µs** ⇒ 判负、不发 Judge
   —— 因为"把每-live launch 的 tiling 从 56 B 抬到 ~8.2 KB"这件事本身可能贵过造表节省，
   而 µs 级格对 ±4 µs 是 ±1.7 均分，方向反了就是净负。
4. `c4/c5/c6` 的 `ntab` 用对（c6 = 512）。

## §5 台账

- **sid：「未发」**（本包从未提交，也未上 9502）
- **判定：判死（桥不存在）**，不发；证据见 `handoff/ours/inbox/PRETABLE_VERDICT.md`
- 所有性能数字标 `[UNVERIFIED]`；本包**不是**候选，只是证据件

## §6 给后来人的两条编译期坑（都真踩过）

1. host 侧 codegen 是 **`-std=c++11`** ⇒ `constexpr` 构造函数**不能有函数体**
   （第一版 `StaticOffsets` 直接编译失败：`'constexpr' constructor does not have empty body`）。
   改用一次性静态初始化（表落 host `.data`，`memcpy` 的源不是栈）。
2. `msopgen gen` 对**已存在的 `-out proj` 目录**返回 **`rc=108`**（重建前先 `rm -rf proj install`）。
3. `NRC_GM_PLANE` 在本包里恒 `0`（`radius.cpp:920-921` 只有 `#define ... 0`），所以 `oIXB` 的
   8192 B 槽是**真预留**的；`(ntab+7)&~7` 项不会溢出到 `oRAW`。**这条对将来任何往 `oIXB` 搬表的机制都成立。**
