# v354-al256 —— 第 152 炮（UB 槽位起点 64 B → 256 B 对齐）

## 1 定罪链（本包凭什么发）

第 150 炮（`GatherMask` `dst != src0`）与第 151 炮（**in-place**，= `v344` 逐字原样）**都崩 `507035`**
⇒ 压实调用的「形状」无罪。逐项对账 `v351` 与 `v344`（本仓唯一真机 8/8 跑过同款压实的代码）后，
剩下的**唯一量差**落在 UB 布局的取整上。官方同题 kernel
`build/refhunt/_driving/kernels__op_kernel__radius.cpp` **L15** 逐字写着：

```
constexpr uint32_t ALIGN_NUM_64 = 64; // CompareScalar function requires 256B alignment.
```

⇒ `CompareScalar` 的 src/dst **要求 256 B 对齐**。三发真机读数与这条完全自洽：

| 包 | 用 `CompareScalar` | 槽位 256 B 对齐 | 真机 |
|---|---|---|---|
| `v332-gridtile-fp32`（第 144 炮） | **否** | 否（64 B） | **8/8 Pass** |
| `v344-seggm-grid`（第 145 炮） | 是 | **是**（`cur=0` 起、槽宽 `NB*4=8192`） | **8/8 Pass** |
| `v350` / `v351`（第 150/151 炮） | 是 | **否**（`LV_MK=288` ⇒ `oC0=320`，整条偏 64 B） | **c3 `507035`** |

`v344` 的取整是 `+ 31u) & ~31u`（32 B），它**没证明** 32 B 够 —— 它的槽位碰巧全落在 256 B 边界上。

## 2 唯一变量

11 处槽位起点：`(cur + X + 63u) & ~63u` → **`(cur + X + 255u) & ~255u`**。
`LV_MK` 仍是 288（**不动掩码大小**）；`CompareScalar`/`GatherMask`/`CreateVecIndex` 的写法与第 151 炮逐字相同。
UB 峰值 +≤2 KB，闸门（188 KB）复核见生成器输出。

## 3 预期

- **c3 `Pass`（或至少不再是 `Runtime Error`）** ⇒ **定罪「`CompareScalar` 需 256 B 对齐」**，稠密扫跑通，
  c4–c6 出读数。此时按 `build/_expect_150.py` 的 k 表算档位，**逐格**报 µs 与 `t/tbest`。
- **c3 仍 `Runtime Error`** ⇒ 对齐无罪 ⇒ 只剩掩码落点大小（官方给 4096 B、v344 给 1024 B、我方 288 B）
  ⇒ 立刻发已备好的 `v353-bigmk`（md5 `2A0430B05E3B2620E76731F66A54FDDD`，门禁 PASS + 真编译 `rc=0`）。
- **`Wrong Answer`** ⇒ 不崩了但语义错 ⇒ 记 `precision`，按相等/槽号/自剔除三处二分。

## 4 读法

1. 首看 c3 三态。不崩就**逐格**给 µs 与 `t/tbest`（`build/_read_shot.py <sid>`，用**实时** `best_time`）。
2. 与第 144 炮逐格比：c3 `2042.967` / c4 `12646.850` / c5 `10340.127` / c6 `9675.800` µs。
3. c1/c2 必须留在 45–50 / 13–20 µs（它们走另一条臂，本包不动）。
4. 报账不许只报均分：八格各自给 `t/tbest` 的绝对变化。

## 5 与 `v351` 的逐字差异

- 11 处槽位取整：`63u` → `255u`（原 64 B → 256 B）。
- 布局上方注释改写（说明为什么 256 B）。
- 其余（`GatherMask` in-place、`CreateVecIndex` 每次重建、平面搬运、距离向量化、`RadiusPut`、空槽收尾）**逐字节未动**。

## §5 门禁

- `tools/pre_submit.py ops/radius/v354-al256 --base ops/radius/v351-gm-inplace` ⇒ **PASS**（S1–S6 全绿，
  S3 只变 2 个文件 = `NOTES.md` + `op_kernel/radius.cpp`，S6 语义格未变）。
- `build/_syn342.py` ⇒ `rc=0  core=57633 B  tu=84691 B`，输出里 `error` 行 = 0（**只证明语法**：
  这个脚本用本仓自写的 shim，本地没有任何 CANN 头）。
- `build/_v354_layout.py` **独立复算**（不读 kernel 的中间变量，只按 14 处 `cur = …` 逐行推）：
  全部 14 个槽起点 ≡ 0 (mod 256)，UB 峰值 74752 / 92672 B。

## §6 真机读数（本包唯一一炮）

**第 151 炮**：sid `6aff7e8185ad43bbe052277b`，`06:56:01`，状态串 `PPESSSSS`。

| 用例 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---|---|---|---|---|---|---|---|
| 判题 | Pass | Pass | **Runtime Error** | Skipped | Skipped | Skipped | Skipped | Skipped |
| µs | 44.497 | 16.077 | — | — | — | — | — | — |

`c3` 报 `ACL error 507035`（`returncode=2`，vector core exception），与第 146/147/148/149/150 炮**同一个读数**。

## §7 判决：本包要证的东西**被证伪了**，但它换来一条硬结论

本包的唯一变量是「UB 槽位起点 64 B → **256 B** 取整」，赌的是官方同题 kernel L15 那句
`// CompareScalar function requires 256B alignment.`。**结果：照样崩。**

⇒ **「`CompareScalar` 的 src/dst 必须 256 B 对齐」这个定罪作废**（已在 `AGENTS.md` §0 顶部块里撤销，
那里同时记着六发连崩的完整表）。连带作废：`v353-bigmk`（它的立论就是「掩码落点大小影响对齐」）
**不要再发**。

本包仍缴获两条：① c1 `44.497` / c2 `16.077` 相对第 144 炮 `46.247` / `17.203` 是 **−3.8% / −6.5%**，
都在仪器噪声带内 ⇒ **把整个 UB 布局按 256 B 重排没有伤到别的臂**（说明布局纪律本身无害，只是无用）；
② 六发连崩把嫌疑人压缩到**只剩一个**（`CompareScalar`），第 152 炮 `v355-mkword-novec` 就是那最后一步二分。
