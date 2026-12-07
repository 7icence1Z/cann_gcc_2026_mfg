# v2265-c5-postS-ign —— c5 `postS` 与 `ignSame` / `qn` 解耦

**血统**：`ops/radius/v2258-c5-combo`（`op_kernel/radius.cpp` md5 `43de4f45977c5966f416f4d611bdf6a2`）
**本包**：md5 `94fe62d95b3e52ebaf3d16cc72872adb`，`343 185 B`，`CRLF=0`，`SyncAll` 数不变，`noinline` 不变。

## 1. 唯一变量（一个语句，`op_kernel/radius.cpp` L5098）

```cpp
// 旧（v2258）
const bool postS = spOK && (!useHalo) && (!a.ignSame) && (qn <= 8);
// 新（v2265）
const bool postS = spOK && (!useHalo) && (((DD) == 3) ? (qn <= 16) : (qn <= 8));
```

两处改动：① 去掉 `(!a.ignSame)`；② `DD == 3`（c5/c7）的 `qn` 门 8 → 16。`DD == 2`（c4 等）一行不动。

## 2. 为什么去掉 `(!a.ignSame)` 是**安全**的（不是"放松门禁"）

`ignSame` 在 `spOK` 臂里有两条腿，由 `postS` 选择：

| 腿 | 代码 | 是否依赖 `u.ppj` 顺序 |
|---|---|---|
| 二分腿 | L5179 `if ((!postS) && (a.r2 < 1.0e29f))` 里的二分删除 | **是**（要求 `ppj` 升序） |
| 向量屏蔽腿 | L5200 起的 6-op 链：`Adds(ppj-qi)` → `Mul` → `Mins(1)` → `Adds(-1)` → `Muls(-1e30)` → `Add(dB)` | **否**（逐 lane） |

- `postS == true` ⇒ 二分腿被 `(!postS)` 挡住，**根本不会执行** ⇒ "排序被跳过"不影响它；
- 向量屏蔽腿逐 lane 计算：净效果恰好是「`ppj[lane] == qi` 的 lane 上 `dB += 1e30`」，
  这些 lane 必然过不了 `CompareScalar(dB <= r2)` ⇒ **自配对在压实前就被排除**，与 `ppj` 的顺序无关。
- 因此 `ignSame = 1` 时 `GatherMask` 压出来的命中集与 v2258 的「排序后」集合**逐位相同**，
  `(!a.ignSame)` 只是保险，代价是把 c5 全部收益关掉。

`qn <= 16`：单批宽度由 `TbB = wcap/as`（c5 = 3）钳死，`qn` 只决定"这个格进不进 postS"，
**不影响每查询的标量排序成本**；放宽只影响"格内查询数 9~16"的格（局部实测 m=20 000 时剩 125 格未进）。

## 3. 本地门禁（`[PROBE]`，本地仿真，**不是平台读数**）

| 项 | 结果 |
|---|---|
| `build/v2202_suite/run_suite.py v2265-c5-postS-ign` | **34/34 PASS**（含 `b1`/`b40`/`b20` 三档拓扑） |
| `p8` c5 形状（`n=57344, m=5120`，`ignSame=0`） | PASS，`poolG = 0`（v2258 为 7） |
| `p8` c5 形状，**`ignSame=1`** | PASS，`poolG = 0`（v2258 为 **1 388**） |
| `p8` c4 形状（`n=24576, m=25600`）`ignSame=0/1` | PASS，`poolG = 1032 / 1040`（与 v2258 相同，`DD==2` 未变） |
| `p8` c5 `m=20000`（格内查询更多） | PASS，`poolG = 125`（`qn>16` 的格仍走原路） |

> `build/_suite_vec.py` 的 **B 列**编译失败是**既有现象**：`v2258-c5-combo` 同样失败（同一个
> `MrgSort<float, false>` 解析错）。A 列 OK。**不是本包引入的回归**。

## 4. 预期增益与预登记判据

**预期**：c5 池排从 1.00/格 降到 0 ⇒ 按 v2262 实测的排序成本（c5 `MrgSort ≈ 10`/次池排 ≈
1 000 cyc/格 ÷3.1 q ≈ 320 cyc/q，占 c5 约 12%）⇒ **c5 预期 −15~25 µs（196.3 → 172~180 µs）**。
若判题 c5 的 `ignSame = 1`，这是**第一次真正打开**该机制。

**预登记判据（发炮前写死，防"回滚贪心"）**：
- `c5 ≥ 190 µs` ⇒ **判死**：说明真凶不是 `ignSame` 门，而是 c5 并未走 `spOK` 臂（或 `qn>16` 普遍成立），
  下一炮必须改用 `RadiusProbeHook` 版插桩（平台不可读计数器 ⇒ 改走"行为可观测"的设计）。
- `180 ≤ c5 < 190 µs` ⇒ 部分兑现，保留并继续查 `spOK`/`qn`。
- `c5 < 180 µs` ⇒ 机制兑现，把同一解耦推广到 `useHalo` 之外的所有格。
- **任何 `WA`/`RE` 或 `34/34` 之外的新失败 ⇒ 立即退役**（本包零新增内存，失败只可能是语义）。

**未发**（本包尚无 sid）。

## 5. 边界自检

- 零新增 UB（只改一个 `const bool`）；零新增 `SyncAll`/`PRINTF`/`getenv`；`workspace[0] = 0` 未动。
- 4 个上传文件体积 `343 185 B < 390 000 B`。
- 红线：未改 `ops/radius/` 既有包，未提交平台，无 git 写操作。
