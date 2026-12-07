# wr544_ready —— `v544-cvidx` 真机测量的**预备**清单（机器不在，**全部未执行**）

> **本文件是"机器回来后照抄就能跑"的命令清单，不是读数。下面没有任何一个真机数字。**
> 写于 2026-11-22，devlab 关机期间（`build\_devlab.py ping` 会失败，别浪费轮次去试）。
> 被测包：[`ops/radius/v544-cvidx`](../../../ops/radius/v544-cvidx/NOTES.md)（内核 md5 `2A691F21F115DBCCB699B8DCCA873DED`，
> `_suite_vec` 29/29，**未发**）。
> 先读 NOTES §6：**这两张表所在的门控臂在判题格上很可能根本不执行** ⇒ 本测量有一半概率读出一个干净的 0。

---

## 0. 一句话任务

`v544-cvidx` 只改了 `RadiusVecGateScan` / `RadiusVecGateScanHalf` 里那两张块内字节偏移表的**构造方式**
（1024 次标量 `idx.SetValue` → `CreateVecIndex`+`Muls`）。要回答两个问题：

| 组 | 问题 | 预期 | 若预期落空 ⇒ 结论 |
|---|---|---|---|
| **①** | 自然路由下，本包比 `v511` 快吗？ | **Δ ≈ 0**（这两张表不在判题格的路径上） | Δ 系统性 < 0 ⇒ 确实有格子落在门控臂上，逐格登记 |
| **②** | 每核"造表"那一段本身净差多少？ | 门控臂被迫执行时 ≈ **−4 ~ −5 µs/核** | ≈ 0 或为正 ⇒ 真机上标量 `SetValue` 远比模型便宜 ⇒ 表格线关闭 |

---

## 1. 建仪器孪生（本机就能跑，**已试过，全绿**）

`wr511_mk.py` 给基础包追加第 4 个 attr `diag`（`diag == 0` 时它与基础包**语义等同**，第 158 步已用 29/29 验过）。
它把要改的文本锚点逐条 `count == 1` 断言 —— 对 `v544-cvidx` **22 条 patch 全部命中**（下面第 3 条是真跑过的预演读数）。

```
python -X utf8 -B build\_mk_v544.py
python -X utf8 -B build\_suite_vec.py v544-cvidx
python -X utf8 -B build\devlab\wr\wr511_mk.py build\devlab\wr\_pkg511 v511-f2cast
python -X utf8 -B build\devlab\wr\wr511_mk.py build\devlab\wr\_pkg544 v544-cvidx
python -X utf8 -B build\devlab\wr\wr511_mk.py build\devlab\wr\_pkg513 v513-armprobe
```

**预演记录（本机，2026-11-22，写 OUT 到 `%TEMP%` 以免污染仓库）**：

| 孪生 | KERNEL_MD5（`wr511_mk` 打**小写**） | `wr511_mk` 结果 |
|---|---|---|
| `_pkg544` | `6180795a436de940d392752ea09b0801` | 22/22 patch 命中 |
| `_pkg513` | `c259c586fbb39a2f1bf26c7d3b40ec03` | 22/22 patch 命中 |
| `_pkg511` | `9C677413D07E4263C243E0CA3DB82E81`（已存在于 `build/devlab/wr/`） | — |

⇒ 那天如果 `_pkg544` 的 md5 **不是** `6180795a…`，说明 `_mk_v544.py` 或 `radius.cpp` 被人动过，**先停下查**。

## 2. 运输 / 编译 / 跑（`wr_stage.py` 的 `PKG` 写死是 `build/devlab/wr/_pkg`）

**每换一个包都必须重新 `up` + `build` + `poll`**，因为 `wr_stage.py:26` 把包目录硬编码成 `_pkg`。
顺序：先 511（基线），再 544，最后 513（可达性正控）。**交替跑两遍**（`511 → 544 → 511 → 544`），
跨包读数会漂（同二进制同格 `9.14 → 16.96 → 18.16 µs`，见 `PORTAL_STATE.md`），交替能把漂移摊到两边。

```
robocopy build\devlab\wr\_pkg511 build\devlab\wr\_pkg /MIR
python -X utf8 -B build\devlab\wr\wr_stage.py up
python -X utf8 -B build\devlab\wr\wr_stage.py build
python -X utf8 -B build\devlab\wr\wr_stage.py poll
python -X utf8 -B build\devlab\wr\wr_stage.py run 20 "0,4"
robocopy build\devlab\wr\_pkg544 build\devlab\wr\_pkg /MIR
python -X utf8 -B build\devlab\wr\wr_stage.py up
python -X utf8 -B build\devlab\wr\wr_stage.py build
python -X utf8 -B build\devlab\wr\wr_stage.py poll
python -X utf8 -B build\devlab\wr\wr_stage.py run 20 "0,4"
robocopy build\devlab\wr\_pkg513 build\devlab\wr\_pkg /MIR
python -X utf8 -B build\devlab\wr\wr_stage.py up
python -X utf8 -B build\devlab\wr\wr_stage.py build
python -X utf8 -B build\devlab\wr\wr_stage.py poll
python -X utf8 -B build\devlab\wr\wr_stage.py run 20 "0,4"
```

（第二遍交替就把上面 12 行原样再跑一次，按 `511 → 544 → 513` 顺序。）

**⚠️ `run` 的第二个参数一次只给一列**：`"0,4"` 是**一次给两臂**（driver 支持逗号列表，`driver.cpp:299-304`），
但**不要把两次 `run` 合成一次多列** —— 历史上多列会 HTTP 504。也别用默认 `dmask=15`（那是四臂，慢且无关）。

## 3. 只读这几列（`driver.cpp` 的 52 格，`D=3` 除 seg 四格外全是 3）

`driver.cpp` 逐格打印 `CELL fp16=… n=… m=… K=… bx=… by=… | d0:… d4:… | d4-d0 med… p10… p90…`
和一行 `HASH d0:… d4:…=d0`。**格序固定**（`driver.cpp:224-296`）：

| 下标 | 形状 | 用途 |
|---|---|---|
| 0–15 | `fp32`，`n ∈ {512,1024,1792,256}` × `(m,K) ∈ {(20,120),(75,32),(40,60),(60,40)}`，`m·K = 2400` | TP1 签名 |
| 16–31 | 同上但 `fp16` | TP1 签名 |
| **32, 33** | **`n = 2048`**，`fp32`，`(m,K) = (20,32)` / `(200,64)` | **① 主格（"c3 形状"：n=2048 档）** |
| **34, 35** | **`n = 2048`**，`fp16`，`(m,K) = (20,32)` / `(200,64)` | **① 主格（fp16 侧，走 `RadiusVecGateScanHalf` 的唯一候选）** |
| 36–39 | 判题真实形状 `n = 8000/20000/60000, m = 4096, K = 64` | 只看 ms 级稳定性 |
| 40,41 | `n = 20000/60000` 的 dtype 对照 | — |
| 42–45 | `n = 20000/60000, m = 256/64/32/256, K = 64` | `m` 小档 |
| 46–51 | seg（`bx=by=2, D=2`）：`n = 512/1024/2500/4097, m=20, K=16` | 本包**不碰** seg 路，可作为"零变化对照" |

⚠️ **`driver.cpp:5` 自己写着**：32 格 TP1 的 `m·K = 2400` ⇒ host 置 `qblk = 0` ⇒ **`RadiusGridScan` 臂**。
⇒ 这具仪器**天生打不到门控臂**（除非 bit9 强推）。这正是 NOTES §6 的独立佐证，也是 ① 预期为 0 的原因。

## 4. 判读

**仪器口径（先读这条，别用错）**：驱动打印的 `dN-d0 med` 是**配对中位差**，`dv[k] = cur[0] - cur[k]`
⇒ **正 = 第 k 臂更快**。空跑校准 `run 20 "0,0"`：配对中位差 `+0.00 ~ +0.28 µs`，p10/p90 ∓1.5 µs
⇒ **分辨率 ±0.3 µs（中位）**。`CELL` 行里 `d0:` 后面的数是每臂 `min()`，**跨发会漂 ⇒ 不许单发引用**。

### ① 自然路由 A/B（主组，必做）

- **用它**：`d4-d0 med`（在每个包**内部**配对算出来的"活"的量）⇒ 跨包比这个数，漂移被抵消一半。
- 比法：`work(544) − work(511)`，只看下标 **32/33/34/35**（n=2048）+ 2/6/10/14（n=1792 小 m）+ 46–51（对照，应恰好 ≈0）。
- **判据**：
  - `|Δwork| ≤ 0.3 µs` ⇒ 门控臂**没跑** ⇒ 本包对判题 = 精确 no-op ⇒ **不发**（NOTES §7 第 5 条）。
  - `Δwork ≤ −1.0 µs` 且两遍交替同向 ⇒ 门控臂**确实跑了**且向量造表真有收益 ⇒ 记逐格 Δ，按均分口径决定发不发。
  - `Δwork` 两遍符号相反 ⇒ 噪声，加 reps 重跑。

### ② 每核"造表"段净差（必做，只多两条命令）

自然路由下这张表**根本没执行**，所以 ② 必须**强制门控臂**。用 `_pkg511` / `_pkg544` 都带的 **bit9 = 512**：

```
python -X utf8 -B build\devlab\wr\wr_stage.py run 3 "0,512"
```

（对 `_pkg511` 和 `_pkg544` 各跑一次，位置在 ① 之后。）

- `diag` bit9 在 `wr511_mk.py` 里的语义（`PATCHES` #17）：**强推门控臂 + `Wr511Burn(a, 8u)`（8 权重）后 return**。
- **bit9「有毒」的真相**（`PORTAL_STATE.md` §③ 记的现象）：`run 10 "0,512"` 的 `d512` 读到 `432~454 µs`
  = 同格 25 µs 的 17 倍 ⇒ 毒的是那 **8 权重烧量（≈ 54~70 µs/权重）**，不是崩。**烧量在两个包里逐字相同 ⇒ 在差值里抵消。**
- **判据**：
  - 先读**可达性**：`d512 ≫ d0`（n=2048 格上按 `v513` 的比例应在 36–60×）⇒ 门控臂代价巨大 ⇒ ① 的 0 是真的；
    若 `d512 ≈ d0 + 450 µs`（即门控臂与 GridScan 同价）⇒ 说明该格平时就在门控臂上，① 必须逐格重读。
  - 再读**净差**：`Δd512 = d512(544) − d512(511)`（两遍交替取中位）⇒ **≈ −4 ~ −5 µs 就是造表段的净差**
    （预期值 `[UNVERIFIED]`，依据 `ENTRY_DECOMP` 的 4~10 ns/次 × 1024 次）。
  - `Δd512 ≈ 0` ⇒ 真机上标量 `SetValue` 被折叠或极便宜 ⇒ 表格线**关闭**，把这条写进 NOTES 后就别再碰。

### ③ 可达性正控（可选，最干净；10 分钟）

`v513-armprobe` 已经把 fp32 两条前置臂关掉（`RadiusBucketScan` 恒不进 + `RadiusGridScan` 门限抬到 `0x7FFFFFFF`），
**没有烧量**。若哪天想把 ② 的 450 µs 烧量彻底拿掉：

- 对 `v544-cvidx` 打同样两处 patch（`op_kernel/radius.cpp`，锚点唯一，都在 fp32 路由里）：
  - `    if (RadiusBucketScan<DD>(a, qs0, qs1, a0, b0, a1, b1)) { return; }` → 前面加 `false && `
  - `    if (a.n >= 256) {   // [v360] 门限 2048 -> 256：…`（**只有 1890 行那条带注释**，1907 行那条不带 ⇒ 唯一）→ `if (a.n >= (int64_t)0x7FFFFFFF) {`
- 得 `_pkg544g`，与 `_pkg513` 直接对拍 `d0`：**差值 = 造表段净差，零烧量、零其他变量**。
- 这条要新建脚本（`build\_mk_v544gate.py`）⇒ **本次没建**（机器不在，不产出无法验证的包）。

## 5. 不许做的事

1. **不许加新的 diag 位**。`wr511_mk.py` 的 bit0–bit16 **全部占满**（bit0/1 跳过写、bit2 入口返回、bit3/4 block_dim、
   bit5/6 核数、bit7/8 spin 尺、bit9 门控臂、bit10 网格、bit11 桶、bit12 倒扫、bit13 桶成本、bit14 V_S、bit15 抽取跳过、bit16 真地板）。
   本清单**只用到已占的 4 与 512**，所以不需要动那把尺子。
   `wr511_ladder.py` 的 "512..4096 是空的" 那句话**已过期**（它和 bit9–bit12 撞车），**别拿它选位**。
2. **不许连 devlab 试**（机器关着）：`build\_devlab.py ping` 必失败。
3. **不许提交判题**：本文件不含任何发炮动作；`build/research/speed/FIRE_QUEUE.txt` 保持空；不碰判题 API。
   按现行判据（只发预期均分 > +0.5 的包），本包只有在 ① 出现系统性负 Δ 时才谈发炮。
4. **不动冻结区**：`wr_stage.py` / `wr511_mk.py` / `driver.cpp` / `wr511_ladder.py` / `shim2dt.h` 一个字节都不改；
   本文件与 `build\_mk_v544.py` 是本轮唯一新增。
5. **`CELL` 行的 `min()` 跨发不许引用**，只认配对中位差；空跑校准（`run 20 "0,0"`）每天第一次上机都要重做。

## 6. 把结果写回哪里

- 真机编译结果（`rc=0`、OUTBIN 指纹）→ `ops/radius/v544-cvidx/NOTES.md` §7 表格逐行补「实测」列；
- 若做了 ① ② ⇒ 在 NOTES 末尾加 `§10 第 N 炮读数`，**只写本包自己的 sid**（未发就写「未发」）；
- 两个包的所有 `run` 原始输出**落到文件**（`build/devlab/wr/wr544_*.txt`），别只在终端里看。
