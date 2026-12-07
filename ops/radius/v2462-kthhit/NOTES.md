# v2462-kthhit —— **不发**（在 cells 臂，c4 判题形状上 `csr=40` ⇒ 本包的改动不执行）

> 血统包：`v2335-us4-fma`（三份冻结文件 md5 与父包相同；唯一改动文件 `op_kernel/radius.cpp`
> 341 659 B，md5 `C805F7D3A7773D2DA0B2211E4AD18CFA`）。本包 4 文件合计 < 390 000 B，`workspace` 未动。
> **sid：未发。状态：lead 已撤销（"不发不删"），保留为记录。**

## 1. 唯一变量

`RadiusGlobalCSR` 内的候选池截断策略：排序前按 `kth` 命中门提前截断，减少进排序池的 proposal 条数
（`pLane` 压实路径不变）。目的是压 `RadiusSortCalib` / `RadiusSortPoolG` 的 proposal 量。

## 2. 为什么它不执行（这是本页的正题）

本包的改动**只活在 `RadiusGlobalCSR` 里**。而在判题 c4 形状上（`n = 15 350`、`m = 7 585`、`bn = 40`、
`k = 32`、`D = 2`、f32、`!seg`），实测臂归属是：

```
csr = 40 / 40 核        （`RadiusGlobalCSR` 返回 true 的核数 = 40）
spcal = 1 038           （≈ 26 池/核 × 40 核）
```

⇒ 在**父包**（`USE_CSR=1`）里 c4 确实全走 CSR，本包的改动**会**执行。
但同一批读数在 `USE_CSR=0` 的 TU 里（`v2469-nocsr` 的 `build/nocsr_arms.py` 实测）变成
`csr=0 / qc=40`（`RadiusQueryCells` 接走 40/40 核、`Σnq = 7 585 == m`）
⇒ **一旦 c4 离开 CSR 键，本包连一个字节的路径都不进**。

**这决定了它不能作为"CSR 内部再优化"的候选去排队**：c4 是不是 CSR 臂已经变成一个 host 选择
（`csr_shaped`），而 cells 臂在判题 c4 上的已发价是 **757.915 µs** 对 CSR 的 **422.170 µs**
⇒ 该族的方向本身还没定，先优化 CSR 内部的目标函数不成立。

## 3. 本地读数（34/34 PASS，但只证语义）

| 项 | 值 |
|---|---|
| 常设套件 | **34/34 PASS**（`build/v2202_suite/run_suite.py v2462-kthhit`） |
| 排序链活性 | `Sort32 > 0` / `MrgSort > 0` / `RadiusSortPoolG > 0` 三列均 > 0（11 个用例） |
| `bn=40` 逐核 | `csr = 40/40`、`spcal = 1 038`（与父包同量级） |
| 预登记 | 未填（lead 撤销早于预登记） |

## 4. 保留价值

1. 它是本项目第一个把"排序 proposal 量"当目标的变体 ⇒ 若将来真出现一条 **c4 必须留在 CSR** 的判据，
   它的 patch 可直接复用（改动只在 `RadiusGlobalCSR` 内部，与 host 键正交）。
2. 它的存在证明了**臂归属必须先量再优化**：这个包在 `USE_CSR=1` 下 34/34 全绿且计数健康，
   但只要 host 那一个布尔翻面，它的价值就是 0。⇒ 以后任何"CSR 内部优化"立项，
   **第一步是跑 `build/nocsr_arms.py` 贴 `csr=`/`qc=` 计数，而不是先改 kernel。**

## 5. 盲点

- 本地不建模 UB 越界 / 32 B 写粒度 / AICore 禁 `unsigned↔浮点`；34/34 PASS 只等于"语义没坏"。
- 本包从未上过判题机 ⇒ **没有任何时间数据**；本页不含任何 µs 声明。
