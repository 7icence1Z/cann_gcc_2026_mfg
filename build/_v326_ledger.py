# -*- coding: utf-8 -*-
# 台账：v326-vecgate 第 137 炮读数；并为第 138 炮准备 v326b-vecgate2（判据修复后的重发）
import io, os, shutil, sys
sys.stdout.reconfigure(encoding='utf-8')

ROOT = r'D:\cann_gcc_2026_mfg'
A = os.path.join(ROOT, 'ops', 'radius', 'v326-vecgate')
B = os.path.join(ROOT, 'ops', 'radius', 'v326b-vecgate2')

S8_137 = '''## 8. 第 137 炮读数（sid `6aff25b185ad43bbe0d6b3b8`，2026-11-20 00:40:40）

| 用例 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---|---|---|---|---|---|---|---|
| `precision` | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 |
| 本发 µs | 54.978 | 15.943 | 3691.403 | 100162.031 | 77788.027 | 3825.006 | 84.955 | 14.827 |
| 第 136 炮 µs | 59.573 | 17.920 | 3725.0 | 100310.5 | 77492.8 | 3830.4 | 87.8 | 13.81 |
| 本发/136 | 0.92 | 0.89 | 0.99 | **1.00** | 0.996 | **1.00** | 0.97 | 0.93 |

**整表 `Pass`（8/8），但逐格与第 136 炮相同（差 ≤11%，都在 µs 格的 ±30% 布局噪声以内）**
⇒ **向量路径在真机上没有跑**。这**不是推测**：本包相对 v325 的**唯一**改动就是向量段 + 一行分派，
两者在**同一个条件编译**里 ⇒「行为与 v325 逐格相同」⟺「该条件编译在真机构建里为假」。

**根因（已定位）**：判据写的是 `#if !defined(RADIUS_IOMODE) && !defined(__aicore__)`。
我判断"真机上 `__aicore__` 是关键字不是宏"——**错**：CANN 头把 `__aicore__` 定义成宏 ⇒ `defined(__aicore__)`
在真机上也成立 ⇒ 整段被排除。

**修复 = `ops/radius/v326b-vecgate2`（第 138 炮）**：开关改成在 `[CORE-BEGIN]` **之外** `#define RADIUS_HAVE_VEC 1`，
宿主模拟只抽取 `[CORE-BEGIN]..[CORE-END]` 之间的原文 ⇒ 本地看不到它、真机整文件编译才看得到。

**本发不亏**：8/8 保持 Pass、逐格零回归，换来一条硬结论——**真机专用段的开关必须定义在 CORE 段之外**。
'''

t = io.open(os.path.join(A, 'NOTES.md'), 'rb').read().decode('utf-8')
i = t.index('## 8. 第 137 炮读数')
t = t[:i] + S8_137
io.open(os.path.join(A, 'NOTES.md'), 'wb').write(t.encode('utf-8'))
print('v326 NOTES §8 已写，字节 =', len(t.encode('utf-8')))

# ---- v326b：拷贝 + 写自己的 §8 ----
if os.path.isdir(B):
    shutil.rmtree(B)
shutil.copytree(A, B)

S8_138 = '''## 8. 第 138 炮（本包）—— 第 137 炮的**判据修复**重发

本包与 `ops/radius/v326-vecgate` 的**唯一**差别：真机专用段的开关从
`#if !defined(RADIUS_IOMODE) && !defined(__aicore__)`（L516/L674，**失效**）
改成 `#ifdef RADIUS_HAVE_VEC`，而 `#define RADIUS_HAVE_VEC 1` 写在 **`[CORE-BEGIN]` 之上**（L102）。
宿主模拟只抽取 `[CORE-BEGIN]..[CORE-END]` 之间的原文 ⇒ 本地看不到这个 `#define`
⇒ 本地照旧跑标量路径做回归，真机构建（编译整文件）才把向量码编进来。

**证据（第 137 炮，`v326-vecgate`，sid `6aff25b1…`）**：8/8 `Pass`，逐格耗时与第 136 炮相同
（c4 `100162.031` vs `100310.5`，c6 `3825.006` vs `3830.4`）⇒ 向量码**没进 TU**。
本包就是把这一个判据改对，**其余一行不动**（§2 的逐行清单、§3 的语义等价证明、§4 的预登记全部沿用）。

### 8.1 预期（沿用 §4，并给"这一发只有两种可能"的判定口径）

- **要么 c1/c4/c6 明显变快**（c4 `100162 → 2500–8000 µs`、c1 `55 → 18–35 µs`、c6 `3825 → 200–700 µs`），
  且 `precision` 仍全 `1` ⇒ 向量门控成立，下一发开 fp16（c3/c5/c7）。
- **要么逐格又和 136 炮相同** ⇒ 说明 `[CORE-BEGIN]` 之外的 `#define` 也没生效（`extract_core` 的边界与我想的不同），
  那时唯一的出路是改用**工具宏**（给 hostsim 三个臂统一定义一个新宏）——不再猜编译器行为。
- **第三种可能**（必须提前写死怎么读）：c1/c4/c6 之一 `precision < 1` ⇒ 门控漏命中，
  按 §7 风险表的顺序查：`Gather` 基址域（`4/8` 是否为字节）→ `WholeReduceMax` 两槽读法 → `nf8` 尾块。
- **若出现 TLE / Runtime Error**：整表作废，说明 UB 布局超限或用未初始化 Tensor；
  下一发把 `VEC_CH` 从 2048 降到 1024（UB 从 ~74 KB 降到 ~37 KB）。

### 8.2 与用户新思路的关系（2026-11-20 00:5x 指示）

用户指出：「tc1/7 可分别用与 tc2/8 一样的思路，毕竟别人这两个差不多快，我们差了好几倍」——
c1/c7 的 `tbest` 是 7.09/7.11 µs，c2/c8 是 5.35/5.18 µs，**榜上是同一档**；而我们是 55.0/85.0 vs 15.9/14.8，
**c1/c7 比 c2/c8 慢 3.5–5.7 倍**。根因在**我们的路径分岔**上，不是"这两格天生难"：

- c2/c8 是多批 ⇒ host 下发 `qblk` 且走 `probe` 三分区 + `bhead` ⇒ 每点单价被摊薄、且有早退；
- c1/c7 满足 `m·k == 2400` ⇒ host 把 `qblk` 置 0、`probe` 关 ⇒ 走的是**最朴素的逐点标量扫描**，
  且填充率只有 12%（2400 槽填 291）⇒ **几乎没有早退**，335k 对点全扫 ⇒ 55 µs 与 fp32 d3 的 15 指令/点
  完全吻合（40 核 × 8.4k 点 × 11 周期 ≈ 55 µs）。
- ⇒ 因此 **c1 的正解就是本包的向量门控**（每 64 点一条指令），本发正是打它；
  **c7 是 fp16 d3 ⇒ 需要同一套门控 + 一次 `Cast<FP16→FP32>`**，排在下一发（`v327b-vecgate-fp16`）。
- 另一条与本包**正交**的便宜杠杆（已实测过 1.19–1.37×）：给 c1/c7 也开 `qblk` 分块倒置扫描
  （`!seg` 时的输出等价性已由 v325 证明）⇒ 可叠在向量路径之外，见 `build/overnight/QUEUE_1120.md`。
'''
t2 = io.open(os.path.join(B, 'NOTES.md'), 'rb').read().decode('utf-8')
i = t2.index('## 8. 第 137 炮读数')
t2 = t2[:i] + S8_138
t2 = t2.replace('# v326-vecgate ——', '# v326b-vecgate2 ——', 1)
# 本包 NOTES 里不许再出现第 137 炮的 sid（台账靠 NOTES 搜 sid 认炮，跨包引用只写包名）
t2 = t2.replace('`6aff25b185ad43bbe0d6b3b8`', '第 137 炮的 sid')
t2 = t2.replace('sid `6aff25b1…`', '第 137 炮的 sid')
io.open(os.path.join(B, 'NOTES.md'), 'wb').write(t2.encode('utf-8'))
print('v326b 已建，NOTES 字节 =', len(t2.encode('utf-8')), ' 含 137-sid:', '6aff25b185ad43bbe0d6b3b8' in t2)
