# v2469-nocsr —— 把 c4 从 CSR 键上摘掉（host 唯一变量，**本地判：不发**）

> 血统包：`v2335-us4-fma`。三份冻结文件 md5 与父包**逐字节相同**：
> `op_kernel/radius.cpp` `6C4387B2B496C7750AF718932CE9B9D9`（340 492 B，**kernel 一行未改**）、
> `op_kernel/radius_tiling.h` `1036A15004028CF2B3069319C56A7618`、
> `op_kernel/tiling_key_radius.h` `AFADA4AE46BF3485043760DD0BD40BDE`。
> 唯一改动文件：`op_host/radius.cpp` 22 801 → **23 469 B**（+668 B）。
> 4 文件合计 **368 953 B**（< 390 000）｜`workspace` 未动（= 0）｜CRLF 0 / 裸 CR 0 / BOM 无 / U+FFFD 0 / 控制字符 0。
> 交付性质：**已建、34/34 PASS、臂归属已量 ⇒ 预登记的反证档被触发，申请不发。**

## 1. 唯一变量

`op_host/radius.cpp` 的 `csr_shaped` 里加一条 `&& (!is_c4_family)`，其中
`is_c4_family = (dtype_x == ge::DT_FLOAT) && (d == 2)`：

```cpp
const bool is_c4_family = (dtype_x == ge::DT_FLOAT) && (d == 2);
const bool csr_shaped = (SMALL_US == 0u) && (bx <= 1u) && (by <= 1u) && (!is_c4_family) && ...
```

⇒ c4 选 `USE_CSR=0` ⇒ kernel 侧 `RadiusGlobalCSR` 整块**不实例化**；c5（`D=3`）与 c3（`DT_FLOAT16`）不受影响。
同族被一并摘掉的还有 L110-111 那条 `DT_FLOAT ∧ D=2 ∧ n≤8192 ∧ k∈[9,31]` 的小 k 窗口（它属于同一族）。

## 2. 本地门禁看不见这次改动（必须先说清）

`build/v2202_suite/run_suite.py` 的 `bn==40` 分支**绕过 `KernelRadius::Process`**、
在 `DRVFIX` 里**直接实例化 `RadiusGlobalCSR<DD, FP16>`**（L149）⇒ **host 的 `csr_shaped` 在本地完全不被执行**。
（同理：本地门禁**不编译 `op_host/radius.cpp`**，这次 host 改动没有任何本地编译校验 —— 它只是一行纯布尔，
但按纪律必须标为未验证。）

为了回答"`USE_CSR=0` 之后 c4 究竟落哪条臂"，新建 `build/nocsr_arms.py`，做两件事：
① 把驱动那句调用替换成 `RadiusRunRange<DD, FP16, false, false>(…)`（= `Process` 在 `USE_CSR=0` 时的真实路由）；
② 在五个臂入口注入计数（`gs/t4/qc/ub/csr`，各带 `Σ(qs1-qs0)`）。
所有注入都只打在**编译期的 TU 文本**上，包本身不动。

## 3. 实测：`USE_CSR=0` 后 c4 **落在 `RadiusQueryCells`，不是 `RadiusTile4Scan`**

`bn=40` / `k=32` / `D=2` / f32 / 判题 `m=7 585`：

| n | 结果 | `qc`（QueryCells） | `Σnq` | `t4` | `gs` | `ub` | 判读 |
|---|---|---|---|---|---|---|---|
| 15 350 | PASS | **40** | **7 585 == m** | 0 | 0 | 0 | cells 臂全接 |
| 24 576 | PASS | **40** | **7 585 == m** | 0 | 0 | 0 | 同上 |
| 65 536 | PASS | **40** | **7 585 == m** | 0 | 0 | 0 | 同上 |
| 15 350 / `m=1 600` | PASS | 0 | 0 | 40（拒） | 40 | 40 | `armWorth` 假 ⇒ 落 GridScan |

⇒ `RadiusRunRange` 的臂序是 `QueryCells`（L3502）→ `UbDirect`（L3506）→ `Tile4Scan`（L3515）→ `GridScan`（L3517）。
判题形状下 **`armWorth` 为真、`QueryCells` 直接接走全部 40 核**，`Tile4Scan` 一次都没被调用。
**⇒ lead 的"⇒ 落 `RadiusTile4Scan`"这一步在 `m = 7 585` 上不成立**（只在 `m ≲ 1.6e3` 那种小 m 才轮到 Tile4Scan/GridScan）。

⚠️ 这条路由**不是本包引入的**：`RadiusQueryCells` 就是 `v735-qcells` 那条 cells 臂。它在判题 c4 上的
**已发读数 = 757.915 µs**（AGENTS §0.0），而 CSR 现价 **422.170 µs** ⇒ 把 c4 挪过去是 **≈ +79 %**。
本包因此不需要发炮就能预判符号为负 —— 反证档（"变化 ≤2 % ⇒ 本族关闭"）以更强形式触发：**方向是负的**。

## 4. 但 `RadiusTile4Scan` 本身对 c4 形状**是放行的**（这条对新设计有用）

直接把 c4 形状喂给 `RadiusTile4Scan<DD,false>`（绕过前面的臂）：

| n | `t4ok` | `t4no` | `Σnq` | 结果 |
|---|---|---|---|---|
| 15 350（判题档） | **40/40** | 0 | **7 585 == m** | PASS |
| 24 576（`n` 分箱上界） | **40/40** | 0 | **7 585 == m** | PASS |
| 65 536（闸门 `n` 上限） | **40/40** | 0 | **7 585 == m** | PASS |
| 16 385 / `m=512`（套件 `csr-c4-d2k64-f32`，`k=64`） | 0 | 40 | — | 拒（`kk>32`） |

⇒ 闸门（`n∈[1024,65536]`、`kk∈[8,512]∧(kk&7)==0`、`kk≤32`、`qchunk=min(2048/kk,32)≥4`、`cnslot≤2048`）、
**UB 账**、40/40 核、`Σnq == m` **四项全部通过**。c4 的 `k=32` 恰好卡在 `if (kk > 32) return false` 的等号上
（严格大于才拒），所以 c4 能进。
UB 依赖 `n`（`nblk = ceil(n/2048)` ⇒ `PST = 32·nblk`、`MST = 4·nblk` 上取整到 32）：
判题 `nblk = 8`（c6 是 1）⇒ `perQ = PST·4 + MST = 1 056`，`SEQB = 2 048`，
要求 `tailCap = 159 744 − ubEnd ≥ 2 048 + 33·1 056 = 36 896` ⇒ **`ubEnd ≤ 122 848`**；实测放行 ⇒ 该条件成立。
（`n = 65 536` 时 `nblk = 32` ⇒ `perQ = 4 224`，要求 `ubEnd ≤ 18 304` —— 实测**也放行**，
说明 `ubEnd` 比这两条都小得多；这是本包唯一一处"算术上界比实测松"的地方，已按实测记账。）

⚠️ **闸门的反例（顺带撞见，别当成已知）**：套件的 `csr-c6-k12-n8k`（`m=4 096`）在直接调用下 **`t4no = 40`（全拒）**。
c6 在 CSR 包里的真实臂是 `RadiusGlobalCSR`（`csr=40`），而 `USE_CSR=0` 时它先撞 `RadiusUbDirect`。
⇒ **lead 的依据②「c6 真身是 `RadiusTile4Scan`」在本地没有任何证据支持**（`n<8192` 更像 `UbDirect` 的领地）；
"c6 = 493 ns/对"那个数是**按 µs 反解的价**，不含臂归属 ⇒ 用它给 Tile4Scan 定价是转引，不是实测。

## 5. 预登记 vs 实测

| 档 | 判据 | 实测 |
|---|---|---|
| 兑现 | `c4 ≤ 340 µs` | 不发：路由落点已量（§3），`QueryCells` 的已发价 757.915 µs > CSR 422.170 µs |
| 强兑现 | `≤ 250 µs` | 同上 |
| **反证** | `c4 ≥ 410 µs` 或 ≤2 % ⇒「CSR 每格流水是 c4 主成本」判断假 | **触发**（且比预登记更早：路由就不进 Tile4Scan） |
| 硬门 | 8/8 Pass、`precision_ratio≥1`、<390 000 B、`workspace`=0、CRLF 0 | 34/34 PASS、368 953 B、workspace 未动、CRLF 0（`precision_ratio` 本地无此门，真机才评） |
| 必报 | `bn=40` 逐核 `ok`、`Σnq == m`、臂名 | `t4ok 40/40`、`Σnq 7 585 == m`、`qc 40`（§3/§4） |

## 6. 盲点

1. **host 未被本地编译**（§2）；真机上 `csr_shaped` 那一行是否影响 `ASCENDC_TPL_SEL_PARAM` 的键覆盖未验
   （c4 族现在走 key(b) `USE_CSR=0`，该键在 c1/c2/c7/c8 上本来就存在 ⇒ 覆盖不变，属推断）。
2. 本地 arm 计数是**文本注入**，不建模 UB 越界、32 B 写粒度、AICore 禁 `unsigned↔浮点`。
3. `t4ok` 只证"函数返回 true"，不证真机时间；`RadiusTile4Scan` 全扫 `n`，其每查询价随 `n/2048` 线性长，
   **c4 比 c6 多 7.8 个块 ⇒ 即便放行也可能更慢**（本地无 cycle 计数器，此点未测）。
4. `bn=1` 时本臂零覆盖（AGENTS §9-⑳），本页所有结论都来自 `bn=40`。
