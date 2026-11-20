> ⛔ **本包未发射，已作废（2026-11-20 07:28）。** 它要回答的问题 —— 「`CompareScalar` 这个 API 本身在真机上能不能执行」 ——
> 已被第 152 炮 `v355-mkword-novec`（sid `6aff85a785ad43bbe059eb49`，8/8 `Pass`）**直接回答：能**。
> 留档原因：它是「把未证 API 单独塞进 8/8 验过的代码里」这个**一发定案**的模板，下次再遇到同类怀疑可直接复用。

# v356-vecsmoke —— 把 `CompareScalar` 单独放进 8/8 验过的代码里跑一次

> 上游 = 第 144 炮 `v332-gridtile-fp32`（真机 **8/8 Pass**）。本包**只加一段孤立调用**，
> 语义是**构造性 no-op**（两个分支写同一个值）⇒ 8 个用例的输出与 `v332` 逐位相同。

## §1 这一发要回答什么

第 146/147/148/149/150/151 炮凡是**真进到**稠密内层的包，无一例外崩在 c3 `ACL error 507035`
（`ACL_ERROR_RT_VECTOR_CORE_EXCEPTION`，`returncode=2`）。六发之间变化过的轴已全部排除：

| 轴 | 两个方向 | 结论 |
|---|---|---|
| `GatherMask` 是否就地 | `dst≠src0`（150 炮）、`dst==src0`（151 炮） | 都崩 ⇒ 无关 |
| 掩码缓冲大小 | 288 B（≥ 2048 bit 的 256 B） | 不是量的问题 |
| UB 槽位取整 | 64 B、**256 B**（151 炮 `v354`，`_v354_layout.py` 独立复算全部 ≡0 mod 256） | 都崩 ⇒ **256 B 对齐不是病因** |

⇒ 只剩一条：**`CompareScalar` / `GatherMask` / `CreateVecIndex` 在真机上从未成功执行过**
（`v344` 的 8/8 是**伪证据**：它自述 `seg` 臂未测，钩子 `!FP16 && a.seg && a.probe && n>=256 && xbe>xb`
对每一格都不可达）。

**本包只有一发，只测一件事：`CompareScalar` 这个 API 本身能不能在真机上执行。**

## §2 做什么（唯一改动）

在 `RadiusGridScan` 的 UB 布局之后（`bidx` 表建好、`PipeBarrier<PIPE_ALL>()` 之后）插入：

```cpp
LocalTensor<uint8_t> smk(TPosition::VECCALC, oCP, 64u);   // 借用 cps 基数表前 64 B（此时未初始化）
Duplicate(scr, 1.0f, 64u);
PipeBarrier<PIPE_V>();
CompareScalar(smk, scr, 2.0f, CMPMODE::LE, 64u);          // 1.0 <= 2.0 全真 ⇒ 掩码应为 0xFFFFFFFF
PipeBarrier<PIPE_ALL>();
const uint32_t m0 = (uint32_t)smk.GetValue(0u);
if (m0 != 0xFFFFFFFFu) { qcl.SetValue(0u, qcl.GetValue(0u)); }   // 语义恒等
```

- **不新增 UB 槽位**（借 `oCP` / `oSCR`）⇒ UB 布局与 `v332` 逐字节相同，
  避开 AGENTS §5.5「加代码会惩罚没碰的 shape」那条坑。
- 只在 `n >= 2048` 且进入网格臂的格子上执行（c3–c6），对 c1/c2/c7/c8 是**未编译到的分支差**——
  但与 `v332` 相比，它们走的是同一份代码、同一套 UB 偏移，读数应与第 144 炮逐格相同。
- 签名 `CompareScalar(dst, src, scalar, CMPMODE::LE, calCount)` 逐字来自本仓稠密族已真机**编过**的调用
  （`v355` L1120 / `v352`），不是记忆里的签名。

## §3 预期 / 读法

| 真机读数 | 判决 | 下一步 |
|---|---|---|
| c3 `507035`（c4–c8 丢读数） | **`CompareScalar` 本身致命** | 稠密压实族**整族封板**，不再调参；转「标量可行域内的提速」（写端 + 网格臂标量内层） |
| 8/8 `Pass`，且 c1/c2/c7/c8 与第 144 炮同 µs、c3–c6 同 µs（±10%） | **API 无罪 ⇒ 崩在上下文** | 下一步二分「上下文」：掩码 `dst` 张量的 element 数口径（64 vs `al/8`）、`CMPMODE`、`PipeBarrier` 位置；把 `v355` 的 `CompareScalar` 换成最小可执行形态 |
| 8/8 `Pass` 但 c3–c6 µs 漂 >10% | 归因失效 | 同字节重发一次量噪声，再判 |

**读法纪律**：只认 `precision == 1.0`；本包语义 no-op ⇒ c1–c8 的 `precision` 必须与第 144 炮**逐格一致**，
任何一格变了就说明烟雾测试不是 no-op（UB 借位踩到了别的东西），此时**读数作废**。
逐格报 `t/tbest` 绝对变化，不许只报均分。

## §4 门禁

- 4 个可上传文件；kernel 体积见下；无 `PRINTF`/`getenv`；全 LF。
- `RADIUS_HAVE_VEC` 在 `[CORE-BEGIN]` 之前 ⇒ hostsim（S1–S6）**看不到向量段**
  ⇒ 必须另跑 `build/_syn342.py`（真机头替身）才能证明它**编得过**。但**编过 ≠ 跑过**。

kernel md5 `807E484052C779F6A9F9B8BA622E26B0`，`96681` B。
