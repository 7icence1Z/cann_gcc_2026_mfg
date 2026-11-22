# v564-lay-alwvg —— 只给热函数 RadiusVecGateScan 加 always_inline（反方向：强制并进 RadiusGridScan）

> **状态：未发**。本文时间数字全部是 devlab 读数，`[UNVERIFIED]`（未经判题机验证）。

## 1. 血统

| 项 | 值 |
|---|---|
| 基线包 | `v511-f2cast` |
| 基线内核 md5 | `578A5F72D1078AB46483E2DB7076E1DA`（140591 B） |
| 本包内核 md5 | `16A74C721D8623BA11293BA2BDFB17CB`（140622 B，Δ 31 B） |
| host / tiling | 与基线逐字节相同 |

## 2. 唯一变量

- `__aicore__ inline void RadiusVecGateScan``__aicore__ __attribute__`

语义**不可能**变化：`noinline` / `always_inline` 是纯代码生成属性，不改变任何计算。
本地门禁：`_suite_vec` 29/29、`_suite_seg` 8/8、`_segchk_pkg` OK。

## 3. 为什么不是已封方向

`v511 → v558`（只给 `RadiusGridScan` 加 `noinline`）在 `long2`（fp32 26000·64·2048 D=3，~1111 µs）上
**−13.1%，6/6 同号，臂内极差 <1 µs，OUTBIN 逐字节同**；而同一份二进制（`v557` 零点臂）读数 −0.6%。
⇒ 真杠杆是 **inline 决策**，不是源码字节数。本包就是在这条轴上做的**正交单变量**：
把属性加在**热函数本身**（`RadiusVecGateScan`，ms 格真正在跑的那一层），
看它是"必须拆"还是"必须并"。

## 4. 预期与判据

判据（lead 定死）：**c4 形与 c5 形各 −8% 以上且 OUTBIN 逐字节相同 ⇒ 才值得上平台**；
任一格不到 −5% ⇒ 不发、继续调旋钮。
反证条件：若 `.o` 与基线逐字节相同 ⇒ 该属性被编译器忽略，本包是空跑（这本身是结论）。

## 5. 判题读数

**未发**。sid：未发。
