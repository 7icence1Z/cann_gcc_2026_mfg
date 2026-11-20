# -*- coding: utf-8 -*-
"""QUEUE 追加 §7.10.8：第 150 炮读数 + v344 真机压实证据 + 151/152 两发已就位。"""
import io, sys
sys.stdout.reconfigure(encoding='utf-8')
P = r'D:\cann_gcc_2026_mfg\build\overnight\QUEUE_1120.md'
t = io.open(P, encoding='utf-8', newline='').read()
assert '\r' not in t
H = '### 7.10.7 ★ 2026-11-20 05:44'
i = t.index(H)

NEW = """### 7.10.8 第 150 炮读数（05:55:01，sid `6aff703585ad43bbe041940b`）：**c3 仍崩 ⇒ 三处删除无罪，前提被推翻**

| 用例 | 状态 | µs | `precision` | 对比 148 炮 |
|---|---|---|---|---|
| 1 | Pass | **45.107** | 1 | 48.240 |
| 2 | Pass | **14.347** | 1 | 19.433 |
| 3 | **Runtime Error** | — | 0 | 同 `507035` |
| 4–8 | Skipped | — | 0 | 同 |

**两条结论**：
1. 探针 1（两次 `GatherMask` 数数）、独立 `mk32` 句柄、"标量清掩码位"**三者都不是崩因** ⇒ 全部无罪。
2. ⚠️ **推翻我自己写过的前提**：`v342`/`v350` 与 `v332` 的网格臂**不是"两处差异"，而是两套算法**
   （`v332` = 格表 `cst/cps` + `Gather` 走格；`v342/v350` = 逐查询稠密扫 + `CompareScalar` + 位压缩压实）。
   ⇒ 「只剩一个无背书项」≠「只剩一个嫌疑项」。崩因必须在稠密扫这段新代码里**二分**。

### ★ 找到本仓唯一"真机 8/8 跑过同款压实"的代码：第 145 炮 `v344-seggm-grid` L1347–L1389

```
Adds(d2,c0,-y0,al); Mul(d2,d2,d2,al); Adds(tt,c1,-y1,al); Mul(tt,tt,tt,al); Add(d2,d2,tt,al);   // L1347–1351
PipeBarrier<PIPE_V>();                                                                          // L1357
CompareScalar(mk, d2, a.r2, CMPMODE::LE, al);                                                   // L1360 ← LE 已证
PipeBarrier<PIPE_ALL>();                                                                        // L1369 标量读前
CreateVecIndex(ix, (int32_t)s, al);                                                             // L1370
PipeBarrier<PIPE_V>();                                                                          // L1371
GatherMask(ix, ix, mk.ReinterpretCast<uint32_t>(), true, (uint32_t)len, {1,1,0,0}, selv);        // L1373 ← in-place
PipeBarrier<PIPE_ALL>();                                                                        // L1375
... ix.GetValue(t) ...                                                                          // L1384
```
**我们的序列与之逐字相同，唯一实质差别 = `GatherMask` 的 `dst ≠ src0`。**
（官方同题 kernel `build/refhunt/_driving/kernels__op_kernel__radius.cpp` L152–L157 也是同一形态。）

⇒ 两发备用包都已建好、门禁 PASS、真编译 `rc=0`：

| 第几炮 | 包 | md5 | 大小 | 唯一变量 | 何时发 |
|---|---|---|---|---|---|
| **151** | `v351-gm-inplace` | `6283EF5E94E8243C7BFCCEDDBFE26E97` | 91545 B | `GatherMask` 改 **in-place**（+每次调用前 `CreateVecIndex` 重建，≈+9%） | **06:25:20 已武装** |
| 152 | `v352-maskword` | `7A326B048E1538187BE715BBF8FCE7EE` | 92639 B | 摘掉 `CreateVecIndex`/`GatherMask`，改**标量扫掩码字**（32 位字跳零，64 读/查询/块） | 151 若仍崩 |

**151 的三态读法**：`Pass` ⇒ `dst≠src` 定罪，稠密扫跑通，按 §7.10.7 的 k 表算档位；
仍 `507035` ⇒ 压实两种形态都无罪 ⇒ 直接转 152；`TLE` ⇒ 稠密扫跑通但慢（先量化 `GRID_QMAX`）。

**152 的三态读法**：`Pass` ⇒ 病灶 = 向量压实段；`Wrong Answer` ⇒ 位序反了（翻 `V352_LSB=0` 单变量再发）；
仍 `507035` ⇒ 病灶在 `CompareScalar` **之前**的向量段（`Adds/Mul/Add`/`Gather` 都是证过的）⇒ 转查调用参数（`qs0/qs1/nq`、`Gather` 的 `nvu`、`Gnb` 选择）。

"""
t = t[:i] + NEW + t[i:]
assert '\r' not in t
assert not [c for c in t if ord(c) < 0x20 and c not in '\n\t']
open(P, 'wb').write(t.encode('utf-8'))
print('QUEUE_1120.md -> %d B' % len(t.encode('utf-8')))
