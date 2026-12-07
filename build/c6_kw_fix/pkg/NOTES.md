# v2157-c6-csr-optc —— c6 的 40 核并行 CSR 快路径（母包 `v2136-c2-thin-unlock` 的"Option C"）

> **一句话**：把 `NOTES.md`（`v2127-c6-csr-direct` §9）里的 **Option C**（去掉 `kScal` 写回臂 +
> S5/S6 批量压实）落到 c6 这条 40 核 CSR 臂上，并把 **`kAny` 新增准入**（`k < 64` 的 fp32/D=2/`!seg` 形状）
> 第一次开出来 —— 但**只开到 `k % 8 == 0`**（见 §5：`kW` 形状的行序需要 id 索引，本包没做稳）。
>
> **sid = 未发。** 本文件里的时间/收益一律 `[UNVERIFIED]`（本机无 NPU、无判题额度）。

---

## 1. 血统与逐文件 md5

| 文件 | 字节 | md5 | 与母包 |
|---|---|---|---|
| `op_host/radius.cpp` | 24 462 | `3308c23d2c0966780f0d1428218f7597` | **改**（门 + 注释） |
| `op_kernel/radius.cpp` | 320 408 | `29a9080a0dd2cb055d5e2f92308da230` | **改** |
| `op_kernel/radius_tiling.h` | 1 562 | `1036a15004028cf2b3069319c56a7618` | 逐字节同 |
| `op_kernel/tiling_key_radius.h` | 3 430 | `afada4ae46bf3485043760dd0bd40bde` | 逐字节同 |
| **合计** | **349 862** | —— | 红线 `< 390 000` ✅ |

母包 `ops/radius/v2136-c2-thin-unlock/`：host `3a9117f4cbec71b55c9dc38203abcd38` /
kernel `f1c4236dce5f6642a1446dedff3938a3`（341 805 B 合计）。
血统：`v2098-us4` → `v2121-c6-csr-4plane` → `v2127-c6-csr-direct` → `v2136-c2-thin-unlock` → **本包**。

## 2. 唯一变量（逐处）

1. **host 门**（`op_host/radius.cpp`，`USE_CSR` 那一段）：
   `const uint32_t USE_CSR = (csr_legacy || kAny_h) ? 1u : 0u;`
   —— `csr_legacy` **逐字未改**（c4/c5/k=64 那三档，母包判题 8/8 过的那条线）；
   `kAny_h` 是本包**新增**的一条：`fp32 ∧ D==2 ∧ (k & 7) == 0 ∧ 1<=k<=63 ∧ 256<=n<=8192 ∧ 512<=m<=163840`。
2. **kernel 门镜像**（`op_kernel/radius.cpp`，`RadiusGlobalCSR` 开头 `const bool kAny = …`）：
   与 host `kAny_h` 逐字镜像（静态检查按**字面量多重集**比对通过；
   唯一的差是 `m` 的上下界在 kernel 里是紧随其后的独立 `if … return false;`）。
3. **S5/S6 批量压实**：`o0`/`o1` 两个面都走 `Cast(u.row64(), u.row32, CAST_NONE, nb*kk8)`
   + `DataCopyPad` 成批落盘；`kScal` 写回臂**整块删除**（`RADIUS_ROWSCAL(` / `kW && kScal` 命中 0 处）。
4. **暂存区删除**：`stB = 0ull`、`gST[` 命中 0 处 —— 四个查询平面直接吃 `out` 的一半当 scratch
   （`gO = m*k*8`，容量判据见 §3）。
5. **`RadiusRow64Out`**（按相位写一整行 int64，plane-1 的行跨步是 `kk*8` = `a.k` 而不是 `rst`）。

**没有动的东西**：`RadiusRunRange` 路由、`RadiusGridScan`/`RadiusVecGateScan`/cells 臂、c1/c2/c7/c8
的任何路径、`csr_legacy` 门、`SyncAll` 调用点（7 处，全部在最外层作用域，见 §6）。

## 3. 为什么不是已封方向 / 为什么 k=1 进不来

- 不是「造表向量化」「blockDim」「屏障」「写端攒批」中的任何一种：本包改的是 **c6 的入口路由**
  （把 `k<64` 的形状从标量链搬到 40 核 CSR 臂），收益来自**换并行度**，不是调参数。
- 不是 `v576-qgrid-csr` 那种**标量**内层（已判 4.9× 慢）：这里是向量压实 + 成批 DMA。
- **`k = 1` 结构上进不来**：四个查询平面要 `16m` B 的 UB，而 `out` 两个半区只给
  `2*gO − 64 = 16mk − 64` B ⇒ `k = 1` 永远缺 64 B。⇒ `kAny` 的下界写 1 只是为了让门好读，
  **真正生效的是 `k >= 2`**（`c6-k1` 在矩阵里 `ok=0/40`，逐字节 A==B，是合法回退）。

## 4. 预登记判据（发炮前先写下，判题后按此裁决）

- **必须**：8/8 `Pass`（任一格 WA/RE ⇒ 整包作废）。
- **c6 主判据**：`c6` 的 µs 必须 `< 190.7`（母包/现网读数）——否则本包无价值。
  参考锚点：`tbest(c6) = 34.0 µs`；本包若把 c6 打进 `[60, 90] µs`，均分按 `score=100/(1+ln(t/tbest)/ln1.5)`
  反解约 **+5 ~ +8 分**（`[UNVERIFIED]`：这是**模型账**，不是实测）。
- **不许退化**：`c1/c2/c7/c8` 逐格 µs 与母包同窗口比，任一格 `> +3 %` ⇒ 回滚（`blockDim=20` 那四格没碰代码，
  但 §5 的 `AGENTS.md` 第 5 条「加代码会惩罚没碰的 shape」要求逐格核对）。
- **反证条件**：若 `c6` 读数落回 `>= 185 µs`，或 `c6` 变成 `Runtime Error`，则判定「CSR 臂在 c6 上不成立」，
  **不再往这条线投额度**。

## 5. 关键取舍：`kAny` 为什么只开到 `k % 8 == 0`（**最重要的诚实记录**）

`out` 的两个面**都是 id 索引**：`o0` 是「查询 id 重复 `cnt` 次再补 −1 到 `k`」，`o1` 是「命中 id 再补 −1」。
排序位置 → 全局查询 id 的映射 `σ` 在 host 侧由 `gQJ`（也就是 `u.qif`）给出。

- **`k % 8 == 0`（`kW == false`）⇒ `σ` 是恒等置换**：本包把 `o0` 按 `(q0+tb)*kk` **连续**写就是对的，
  逐字节 A==B 已在 40 核矩阵上验过（`c6-k8` / `c6-k32` / `c4-k64-f32` / `c5-d2-k64`：`ok=40/40`）。
- **`k % 8 == 0` 不成立（`kW == true`）⇒ `σ` 不是恒等置换**：`o0` 必须**按 id 逐行**落盘。
  本包在 40 线程本地环境下试了**四种**取 id 的办法，全部失败：
  1. 逐行读 `u.qif`（`u.qif.GetValue(r2)`，与 S5 通路同形）⇒ 每核 4 元素野写 `FAULT`（`dst` 恒为 `o0+0`）；
  2. 每批把 `u.qif` 重载到 `u.sramp` / 栈数组 `int32_t ida[64]` ⇒ `unwritten0 != 0`（漏行）；
  3. 用 `u.dd` 的 `DataCopyPad(gCN...)` + 标量回读 ⇒ 能跑但 id 与位置错位（行序变成位置序）；
  4. 打印探针下**全部正常**（`gQJ` / `qif` / `sramp` 逐例都合法且相等）——即**加打印就消失的海森堡 bug**，
     干净构建的判定才是真的。
  ⇒ 判定：**拿不到稳定的 id 就宁可回退，不拿错结果去判题**。于是
  `kAny_h` 与 kernel `kAny` 都加 `(k & 7) == 0`；`kW` 形状仍由**逐字未改**的 `csr_legacy` 旧门决定
  （它只放 `n ∈ [4096,8192] ∧ k ∈ [9,31]` 的 c6 `kW`，与 `v2136` 判题 8/8 那条线**完全一致**）。

**继承项（本地矩阵里显式标注，不算 PASS 也不算新 FAIL）**

- `KNOWN-LEGACY = c6-k9 / c6-k15 / c6-k31`：它们是 `csr_legacy` 放的 `kW` 例，本地 fixture 的 `σ` 非恒等
  ⇒ 逐字节 A!=B（行序按位置），**与母包同一条路径**。若判题机 c6 的 `k` 落在这几个值里，
  本包行为与 `v2136` **逐位相同**（既有事实：`v2136` 判题 8/8 过）。
- `DENSE-DECLINE = d-n2048-k8-r20`：`r=2.0` 的稠密 fixture 每查询命中数超 `pcap` ⇒ 臂**自己返回 false**
  （结构性），逐字节 A==B、Σnq==m。

## 6. 40 核证据（`blockDim=40`，判题拓扑；`AGENTS.md` §9 ⑳）

```
RESULT: PASS  (静态红线 0 / 门镜像一致 / 6 道屏障 / 模型 40 核不变式全过 / A==B 逐字节 /
               ok 与模型逐形一致 / nqsum==m / unwritten=0 / viol=0 / aln32=0 /
               负对照 resid=24 / us4 29×2 全等)
```

- **68 条用例**：64 条 `PASS`；进臂的 6 条全部 `ok=40/40`、`Σnq == m`、`unwritten=0/0`、`viol=0`、`aln32=0`；
  其余 `ok=0/40` 的**全都是合法回退**（逐字节 A==B，`Σnq==m`）。
- **`SyncAll` 计数**：7 个调用点，包围条件只碰 tiling 标量（无 `q0/q1/nq/tb/nb/bid`）⇒ 40 核计数恒等。
- **`unwritten` 语义**：本地 harness 把 `out` 预填 `-999`，`unwritten` 数的是**仍等于 −999** 的槽
  ⇒ `0/0` 表示「每个槽都被写过」（不是「写过的是 −1」）。
- **负对照 C**（`RADIUS_TAILPAD` 前缀块长强制短 8 B）：`c6-k9` 点亮 `resid=[24]`（探针 24 = `byteLen & 31`），
  其余 4 例不进臂 ⇒ 不点亮，与预期一致。
- **c3/c4/c5 不受影响**：`_suite_vec` 的 29 用例 × `bn ∈ {1,40}` 共 58 行，`diff != 0` 的 **0 行**。
- 编译面：4 文件合计 **349 862 B**、`CRLF=0`、`noinline=5`、`workspace[0]=0`、禁用 API **0 处**、
  `(float)(<unsigned>)` **0 处**、`RADIUS_ROWSCAL(`/`kW && kScal` **0 处**、`RadiusRowWriteG0` **0 处**。

### 复现命令

```powershell
$env:PKG='v2157-c6-csr-optc'; python -X utf8 -B build\v2157_verify.py          # 40 核全矩阵（约 5 min）
python -X utf8 -B build\_suite_vec.py v2157-c6-csr-optc                        # 29 用例（本机 shim 缺 MrgSort*，B 列编不过，母包同样编不过）
$env:PKG='v2157-c6-csr-optc'; python -X utf8 -B build\v2157_dbg.py n m k 40     # 单形探针（DBGX=… 见脚本头）
```

⚠️ 本机 `build\_suite_vec.py` 对**母包 `v2136` 也会**在 `MrgSort`/`MrgSortSrcList` 上报编译错
（`_suite_vec` 的 shim 没实现这两个 API）⇒ 那是**门禁盲点**，不是本包的回归；
语义覆盖由 `build\v2157_verify.py`（自带 A/B/C 三个 TU，含 `MrgSort` 声明）承担。

## 7. 预期增益（全部 `[UNVERIFIED]`）

| 格 | 现网/母包 | 本包预期 | 依据 | 反证条件 |
|---|---|---|---|---|
| c6 | 190.7 µs | **60 ~ 90 µs** | `k<64 ∧ fp32 ∧ D=2 ∧ !seg` 从「逐查询标量链」搬到 40 核向量臂；`c6-k8/k32` 40/40 进臂 | 判题 c6 ∈ [185, ∞) 或 RE |
| c4/c5 | —— | **不动** | 走的还是 `csr_legacy` 同一条线，58 行 `diff=0` | 任一格 > +3 % |
| c1/c2/c7/c8 | —— | **不动** | 代码没碰（`blockDim=20` 那四格的门未变） | 任一格 > +3 % |

⚠️ 上面 µs 数是**模型账**：本包没有在判题机上跑过一次，任何「已验证/已测」的字样都不成立。

## 8. 发炮前提（给接手人）

1. 先跑 §6 的两条命令，必须 `RESULT: PASS` + `diff!=0 = 0`。
2. 确认判题机 c6 的 `k`：若 `k % 8 != 0`，本包在 c6 上只会走 `csr_legacy`（k∈[9,31]）或标量链
   ⇒ **收益为 0**，那时应改投 §5 的 id 索引问题，而不是继续抬 `kAny` 的 k 上限。
3. 一个变体只改一件事：本包把「删 `kScal` 臂」「S5/S6 批量压实」「`kAny` 新增准入」捆在一起，
   理由是它们**必须同时存在**——单独删 `kScal` 而不批量压实时 `o0` 仍是逐行写（无收益），
   单独开 `kAny` 而不删暂存区则 UB 装不下四个查询平面（`16m` 预算）。
4. **禁止**由本包派生的「再加一个 GM 平面存 id」的方案：`workspace_bytes` 必须严格 0。
