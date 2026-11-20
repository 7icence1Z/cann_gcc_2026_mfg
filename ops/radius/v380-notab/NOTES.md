# v380-notab —— 拆平面「免表」：**语义全对、逐字节相同，但慢 2.5~3.5 倍 ⇒ 封存作证据，永不发**

> 本文件只写本包自己这一炮。引用的别炮一律只写包名，不抄它的 sid。
> 包内刻意不含任何 24 位十六进制（台账 `tools/shots.py` 靠它认炮，写进来会污染归账）。

## 0. 一句话

把 `RadiusGridScan` 里 `ix`（`e*DD*4` 字节偏移表）的 `ntab` 次标量 `SetValue` 换成
「GM 跨步 `DataCopyPad` 直取平面」后，**表确实没了、结果逐字节对、编译和运行都干净** ——
但每点每平面要多花 **5~11 ns** 的 4 B 块传输，而造表只要 **5 ns/项且一次管 `DD` 个平面**
⇒ **净慢 0.29× ~ 0.88×**。这是「免表」这条线的终局：**不是做不出来，是做出来更慢。**

## 1. 唯一变量（逐字 diff）

```diff
-#define NRC_GM_PLANE 0
-#endif   // 0 = 交织整块 DataCopy + DD 次 Gather 拆平面（= v332/第 140、144 炮**已上机证过**的搬运方式）⇒ 默认
-#endif                   // 1 = 平面里直接算（strided DataCopyPad，blockLen = 4 B，**未经真机验证**；快一点，只在 0 路读数可归因后才可切）
+// ===== [v380-notab] 拆平面「免表」：本包唯一变量 = 这一行的 0 -> 1 =====
+//   0 路（= v373 基线）：GM 整块交错 DataCopy 进 `raw` → 用**一张 ntab 长的字节偏移表 `ix`**
+//     （`ix[e] = e*DD*4`）做 DD 次 `Gather` 拆出 c0/c1/c2。
+//     ⇒ 每核每次启动都要跑 `for (e<ntab) ix.SetValue(...)`：ntab = min(n,NB)，是纯固定开销。
+//   1 路（本包）：`c0/c1/c2` 直接从 GM 按平面下标 `nbase*DD + d` 起、用**跨步 `DataCopyPad`**
+//     （`blockCount=nvu, blockLen=4, srcStride=(DD-1)*4, dstStride=0`）取出来。
+//     ⇒ `ix` 表**不再需要存在**（`oIXB` 槽位同时归零）、`raw/rawH` 槽位归零、DD 次 `Gather` 与
+//        `Duplicate(VEC_FAR)` 全部消失。
+//   `ixs`（恒等表）**保留**：`GatherMask` 的 src0 仍然要它（命中压实取块内下标）。
+#define NRC_GM_PLANE 1
+#endif
+#endif
```

`op_kernel/radius.cpp` 之外三个文件与基点逐字节相同（host 的 md5 与基点一致）。
内核 98630 B（基点 98056 B，**+574 B 全是注释**）。

## 2. 这一支在做什么（`radius.cpp` L1097-1107 / L1129-1131 / L933-943）

| | `NRC_GM_PLANE=0`（基点） | `NRC_GM_PLANE=1`（本包） |
|---|---|---|
| GM→UB | 一次稠密 `DataCopy`（`nvu*DD*4` B，交织） | **DD 次** `DataCopyPad{dst, src, {blockCount=nvu, blockLen=4, srcStride=(DD-1)*4, dstStride=0}, {}}` |
| 拆平面 | 3 次 `Gather(c_d, raw, ix, d*4, nvu)` | 无（数据已经是平铺的） |
| `ix` 表 | `ntab` 次 `SetValue(e, e*DD*4)` | **没有这张表** |
| `raw`/`rawH`/`oIXB` 槽位 | 有 | **0 字节** |
| `ixs` 表 | `ntab` 次 `SetValue(e, e)` | **仍然要造**（`L1178` `GatherMask(sel, ixs, mk8…)` 的 src0） |

`srcStride` 的口径（块间 **gap**，GM 侧**字节**）取自真头文件 `kernel_struct_data_copy.h:187`；
本次真机逐字节相同就是这条口径的第二个证据（第一个是 v332 的 `srcBaseOffset` 0/4/8 加性实验）。

## 3. 正确性三证（全部真机，`rc=0`、`verify=PASS`、`mismatches=0`）

| 证 | 读数 |
|---|---|
| ① **能过昇腾编译器** | `BUILD_RC=0`、`INSTALL_RC=0`、零 `error:`/零 `undefined reference`（**全仓第一次让 `#if NRC_GM_PLANE` 这一支进真机编译器**） |
| ② **运行不报错** | 八档全部 `rc=0`，无 `507035` / `EZ9999` / `aivec error`；4 B 非 32 B 对齐的 GM 基址被 `DataCopyPad` 接受（**「不放宽基址」这条风险解除**） |
| ③ **OUTBIN 逐字节相同** | 见下表，A = `v373-ntab` 逐字副本，B = 本包，每格多轮 |

| 形状 | 轮数 | A = B 的 OUTBIN 前 8 位 |
|---|---|---|
| `D=3 n=1024` fp32 | 5 | 同 |
| `D=3 n=16385` fp32 | 5 | 同 |
| `D=2 n=2048` fp32 | 5 | 同 |
| `D=2 n=4097` fp32 | 4 | 同 |
| `D=2 n=16385` fp32 | 5 | 同 |
| `D=3 n=2048` fp32 | 3 | 同 |
| `D=2 n=1025` fp32 | 3 | 同 |
| `D=2 n=2048` **fp16** | 2 | 同（但见 §5 的保留） |

> ⚠️ 本地 `build\_suite_vec.py` 上的 6 个 fp16 用例**并不相同**（跨 4 B 读到的是两个 `half`）。
> 真机 fp16 那两轮却逐字节相同 ⇒ 说明该 fp16 形状没有走到这条 4 B 读法的坏车道，
> **不构成「fp16 也安全」的证明**。本包按 **fp32-only** 看待。

## 4. 真机计时（同锁背靠背、30 reps、报每轮 median 的均值；A = 基点）

| 形状 | A µs | B µs | B/A |
|---|---|---|---|
| `D=3 n=1024` fp32 | 30.36 | **105.94** | **0.29×** |
| `D=3 n=2048` fp32 | 41.84 | **103.85** | **0.40×** |
| `D=3 n=16385` fp32 | 39.9 | 97.3 | 0.41× |
| `D=2 n=1025` fp32 | 30.86 | 51.05 | 0.60× |
| `D=2 n=2048` fp32 | 38.55 | 47.27 | 0.82× |
| `D=2 n=4097` fp32 | 36.77 | 45.57 | 0.81× |
| `D=2 n=16385` fp32 | 39.16 | 49.26 | 0.79× |
| `D=2 n=2048` fp16 | 38.67 | 47.03 | 0.82× |

## 5. 为什么不发（本包唯一的价值）

**造价对比（都是实测，不是模型）**：

- 造表：`ix` 一项 = **4.9~5.1 ns**（本仓 n=1024 两表 10.2 µs、n=2048 两表 18.9 µs 的专用 A/B 反解）；
  且**一次造表管 `DD` 个平面**（`Gather` 三次复用它）。
- 免表：4 B 块跨步 `DataCopyPad` = **5~11 ns/点/平面**，`DD=3` 时要付三次。

⇒ `DD=3` 免表**贵约 3 倍**，`DD=2` **贵约 2 倍**。上表 `D=3` 掉到 0.29× 与这个账一致
（`n=1024 D=3`：省 5.1 µs 造表，多付 ≈81 µs 搬运）。

**结论**：造表不可能被「少搬一次数据」打败，只能被「更便宜的写表」打败；
而写表向量化那条线另有多炮 RE（不在本包范围）。⇒ **本包不发，留作「这一支能编、能跑、语义对」的证据。**

## 6. 门禁记录

| 门 | 结果 |
|---|---|
| `build\_suite_vec.py v380-notab` | **FAIL 6/29** —— 六处全是 fp16（见 §3 注）；fp32 23 处全 PASS |
| `build\_syn_new.py` | `fail = 0 / 17`（**注：该脚本按内置清单枚举，17 个包不含本包**，本节不构成本包的语法门） |
| 真机 `build.sh` | `rc=0`（本轮真机编过两次，均 0） |
| `507035` / `EZ9999` / `aivec` | 无 |

## 7. 复现

```bash
# 本包 = ops/radius/v373-ntab 的逐字副本，唯一改动 = 上面那一行 #define
python -B build\_suite_vec.py v380-notab        # 预期 FAIL 6/29（全 fp16）
python -B build\devlab\harness\h60_upload.py v380-notab ops\radius\v380-notab
# 真机：msopgen 生成骨架 -> 覆盖 4 文件 -> build.sh -> 私有 install -> driver2 A/B
```
