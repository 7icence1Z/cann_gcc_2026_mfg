# v352-maskword —— 第 152 炮（摘掉 `GatherMask` 压实，改标量扫掩码字）

## 1 为什么发这一发

只在第 151 炮 `v351-gm-inplace` **仍读 `Runtime Error` / `ACL error 507035`** 时才发。
那时 `GatherMask` 的**两种形态**（`dst≠src0` 与 in-place）都崩过，而 `CompareScalar` 本身是
第 145 炮 `v344` 真机 8/8 证过的（L1360 同位同形）⇒ 把「压实」这一步整个换成标量扫掩码字，
就能把病灶夹到"`CompareScalar` 之前"还是"`CompareScalar` 之后"。

## 2 预期

- **c3 `Pass`，c4–c6 出读数** ⇒ 病灶 = `GatherMask`/`CreateVecIndex` 这段压实（向量单元）；
  读 k 表（`build/_expect_150.py`）算档位。**这是最好的结果**。
- **c3 `Wrong Answer`** ⇒ 不崩了，但掩码字**位序**与假设相反（LSB-first 假设错）⇒ 翻 `V352_LSB=0` 再发一发。
- **c3 仍 `507035`** ⇒ 病灶在 `CompareScalar` 及其之前的向量段（`Adds/Mul/Add`、`Gather`）——
  但那三者都是 v332/v344 真机证过的 ⇒ 此时要把嫌疑转到"**这个函数被谁调用/参数**"上（例如 `qs0/qs1/nq`、
  `Gather` 的 `nvu`、`GNB` 的选择），而不是继续怀疑 API。
- `TLE` ⇒ 标量扫比预期贵（每查询 64 字 + 移位）⇒ 减 `GRID_QMAX` 轮次或抬块宽，别再动压缩形态。

## 3 读法

1. 首看 c3 三态；只要不崩就**逐格**报 µs 与 `t/tbest`（`build/_read_shot.py <sid>`，用实时 `best_time`）。
2. c4/c5/c6 与第 144 炮（12646.850 / 10340.127 / 9675.800 µs）逐格比。
3. c1/c2 必须在 45–50 / 13–20 µs 区间（它们走标量臂，本包不动）。

## 4 与 `v350` 的逐字差异（唯一变量 = 压实方式）

- 删除 `uint64_t selCnt`、`GatherMask(sel, ixs, …)`、以及 `sel.GetValue` 取值循环。
- 新增 `LocalTensor<uint32_t> mk32w = mk8.ReinterpretCast<uint32_t>();` + 掩码字扫描（`nw = ceil(nvu/32)`）。
- `CompareScalar`、平面搬运、距离向量化、`RadiusPut`、空槽收尾**逐字节未动**。
- UB 布局未动（`mk8`/`sel`/`ixs` 声明保留，仍与 v342/v350 逐位相同）。
