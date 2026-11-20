# -*- coding: utf-8 -*-
import io, os, hashlib, sys
sys.stdout.reconfigure(encoding='utf-8')
ROOT = r'D:\cann_gcc_2026_mfg'

# 1) 时间口径对齐 shotlog（00:37:05）
p = os.path.join(ROOT, 'ops', 'radius', 'v326-vecgate', 'NOTES.md')
t = io.open(p, 'rb').read().decode('utf-8').replace('2026-11-20 00:40:40', '2026-11-20 00:37:05')
io.open(p, 'wb').write(t.encode('utf-8'))

# 2) FIRE_1119.md 追加 §4.107
F = os.path.join(ROOT, 'build', 'overnight', 'FIRE_1119.md')
f = io.open(F, 'rb').read().decode('utf-8')
assert '\r' not in f
add = '''
### §4.107 第 137 炮 `v326-vecgate`（2026-11-20 00:37:05，sid `6aff25b185ad43bbe0d6b3b8`）

**设计**：给 fp32 且单批（`!seg`）的三格（用例 1/4/6）加**向量门控扫描**——每 2048 点一次 `Gather` 解交错，
每条查询用向量算指示向量、`WholeReduceMax` 按 64 点一组合并、只在"有命中"的 64 点块上做标量精确复核。
语义靠"门是超集 + 门内用原函数 `RadiusDist2<=a.r2` 复核 + 遍历次序与原 `[0,n)` 升序一致"保证逐字节相同。
**全新 API 面**：`LocalTensor/GlobalTensor/DataCopy/Gather/WholeReduceMax/Duplicate/CreateVecIndex/Muls(int32)/SetFlag/WaitFlag/PipeBarrier`
—— 仓里**第一次**出现向量码（此前所有变体 UB 用量 = 0）。

**读数（8/8 `Pass`，`precision` 全 1）**

| 用例 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---|---|---|---|---|---|---|---|
| µs | 54.978 | 15.943 | 3691.403 | 100162.031 | 77788.027 | 3825.006 | 84.955 | 14.827 |
| 第 136 炮 | 59.573 | 17.920 | 3725.0 | 100310.5 | 77492.8 | 3830.4 | 87.8 | 13.81 |

**判决：向量路径没在真机上跑。** 逐格与第 136 炮相同（c4 `1.00×`、c6 `1.00×`），而本包唯一改动就是向量段 + 一行分派，
两者在同一个条件编译里 ⇒「行为逐格相同」⟺「条件编译在真机构建里为假」。
**根因**：判据 `!defined(__aicore__)` —— 我错在以为真机上 `__aicore__` 是关键字；**CANN 头把 `__aicore__` 定义成了宏**。
**修复**（第 138 炮 `v326b-vecgate2`）：开关改为在 `[CORE-BEGIN]` **之外** `#define RADIUS_HAVE_VEC 1`，
宿主模拟只抽取 `[CORE-BEGIN]..[CORE-END]` 中间的原文 ⇒ 本地看不到它，真机整文件编译才看得到。
**代价**：0（8/8 保持、逐格零回归）。**收获**：一条通用纪律 —— **真机专用段的开关必须定义在 CORE 段之外**。

**顺带落实的用户新思路（00:5x）**：c1/c7 的 `tbest`（7.09/7.11）与 c2/c8（5.35/5.18）**在榜上是同一档**，
而我们 55.0/85.0 vs 15.9/14.8 ⇒ **c1/c7 比 c2/c8 慢 3.5–5.7 倍，是我们自己的路径分岔造成的**：
c1/c7 满足 `m·k == 2400` ⇒ host 把 `qblk` 置 0、`probe` 关 ⇒ 走最朴素的逐点标量扫描，且填充率只有 12%
⇒ 几乎无早退、335k 对点全扫 ⇒ 55 µs 与 fp32 d3 的 15 指令/点完全吻合（40 核 × 8.4k 点 × 11 周期 ≈ 55 µs）。
⇒ c1 的正解就是向量门控；**c7 是 fp16 d3，需要同一套门控 + 一次 `Cast<FP16→FP32>`**，排下一发。
另有一条正交的便宜杠杆：给 c1/c7 也开 `qblk`（`!seg` 等价性已由 v325 证明），实测过 1.19–1.37×。
'''
f = f.rstrip('\n') + '\n' + add
io.open(F, 'wb').write(f.encode('utf-8'))
print('FIRE_1119.md 已追加 §4.107，字节 =', len(f.encode('utf-8')))

# 3) v326 与 v326b 的 kernel 必须逐字节相同
h = lambda q: hashlib.md5(io.open(os.path.join(ROOT, 'ops', 'radius', q, 'op_kernel', 'radius.cpp'), 'rb').read()).hexdigest()
print('v326 kernel md5 =', h('v326-vecgate'))
print('v326b kernel md5 =', h('v326b-vecgate2'))
