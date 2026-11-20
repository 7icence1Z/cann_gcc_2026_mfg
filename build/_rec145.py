# -*- coding: utf-8 -*-
"""第 145 炮记账：shotlog + FIRE §4.116 + v344 NOTES §5/§6。"""
import io, sys, os
sys.stdout.reconfigure(encoding='utf-8')
R = r'D:\cann_gcc_2026_mfg'

SID = '6aff540185ad43bbe0223918'
TIME = '2026-11-20 03:54:39'
VAR = 'v344-seggm-grid'
R8 = [47.554, 16.973, 2045.567, 12523.213, 10294.442, 9675.906, 59.044, 14.163]
R144 = [46.247, 17.203, 2042.967, 12646.850, 10340.127, 9675.800, 56.607, 13.537]
TB = [7.087, 5.350, 53.861, 493.743, 205.281, 145.173, 7.107, 5.177]
import math
def sc(t, b): return 100.0 / (1.0 + math.log(t / b) / math.log(1.5))
s145 = [sc(a, b) for a, b in zip(R8, TB)]
s144 = [sc(a, b) for a, b in zip(R144, TB)]
rat145 = [a / b for a, b in zip(R8, TB)]
print('mean145=%.2f mean144=%.2f' % (sum(s145) / 8, sum(s144) / 8))
print('ratios', ['%.2f' % x for x in rat145])

# ---------- 1) shotlog ----------
p = R + r'\build\shotlog.tsv'
t = io.open(p, 'rb').read().decode('utf-8')
assert '\r' not in t
old_last = t.rstrip('\n').split('\n')[-1]
print('OLD LAST:', old_last[:120])
newrow = '\t'.join([TIME, VAR, SID, 'Pass prec=1 47.554us', 'Pass prec=1 16.973us', 'Pass',
                    '3-7=PPPPP 8=P@14.163us'])
t2 = t.rstrip('\n') + '\n' + newrow + '\n'
io.open(p, 'wb').write(t2.encode('utf-8'))
print('shotlog rows', len(t2.strip().split('\n')) - 1)

# ---------- 2) FIRE_1119.md ----------
p = R + r'\build\overnight\FIRE_1119.md'
t = io.open(p, 'rb').read().decode('utf-8')
assert '\r' not in t
assert '§4.116' not in t
sec = []
sec.append('''
---

## §4.116 第 145 炮，`v344-seggm-grid`（2026-11-20 03:54:39，sid `6aff540185ad43bbe0223918`）—— 8/8 `Pass`，**预登记落空（c3 一动不动），但换来两件更有用的东西**

**读数 µs**：`[47.554, 16.973, 2045.567, 12523.213, 10294.442, 9675.906, 59.044, 14.163]`
（衍生均分 **15.96**，第 144 炮同口径 15.99 ⇒ 逐格全在漂移内）

| 用例 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---|---|---|---|---|---|---|---|
| 第 145 炮 µs | 47.554 | 16.973 | **2045.567** | 12523.213 | 10294.442 | 9675.906 | 59.044 | 14.163 |
| 第 144 炮 µs | 46.247 | 17.203 | 2042.967 | 12646.850 | 10340.127 | 9675.800 | 56.607 | 13.537 |
| 本发/144 | 1.03× | 0.99× | **1.00×** | 0.99× | 1.00× | 1.00× | 1.04× | 1.05× |
| `t/tbest` | 6.71× | 3.17× | **37.98×** | 25.36× | 50.15× | 66.65× | 8.31× | 2.74× |

**这一发做了什么**：`v332`（网格）+ `v338`（g1 的 `seg` 臂 `CompareScalar`+`GatherMask`）的**机械合并**，既有行一行未改。

### 拿到两件事

**① 三个新 API 在判题机 CANN 上确实存在（这是本发最大的价值）。**
`v344` 的 kernel = 106550 B，`CompareScalar` / `GatherMask` / `CreateVecIndex` / `ReinterpretCast` 全部在
`#ifdef RADIUS_HAVE_VEC` 里**参与编译并且编过了** ⇒ g5 的 `v340-gridgm`（格内稠密向量扫）、c3 的 fp16 网格都**解锁**。
g1 那条"版本号未核实、可能不存在"的单点风险**就此结案**。

**② 我的 case→臂 映射错了第三处：`c3` 不是 `seg` 标量臂，是 fp16 臂。**
铁证是 `ops/radius/v331-2dtile-fp32/NOTES.md:210`：「c3 `2589.167` → **`2294.123`**（1.13×）——
第 140 炮加了 **fp16 臂**（`RadiusVecGateScanHalf`）当发兑现」，且 `v328-vecgate-fp16/NOTES.md:168` 就写着
**「c3（fp16 d3）」**。第 144/145 炮的 2043/2046 与 2294 相差 1.12×，**正好是未触碰格的自然漂移带（1.09–1.23）**。
⇒ 这解释了预登记为什么落空：`v338`/`v344` 的钩子要求 `!FP16`，**对 c3 是构造性 no-op**。
⇒ 连带修正：`GridScan` 的门 `!FP16` 也把 c3 挡在网格外面 —— **这才是 c3 停在 37.98× 的真正原因**；
它和 c4/c5 是同一类"每查询全扫"的病灶，只是 dtype 不同。

### 预登记结算

| 格 | 预登记 | 实测 | 判决 |
|---|---|---|---|
| c3 | 120–500 µs | 2045.567 | **落空**（构造性 no-op） |
| c4/c5/c6 | ±15% | 0.99–1.00× | 成立 |
| c1/c7/c2/c8 | ±15% | 1.03/1.04/0.99/1.05× | 成立 |

**纪律记录**：这一发没有白烧 —— 它用掉了 1 次额度，换回"API 存在"与"c3 = fp16"两条**改变排期**的事实。
但不许把它记成"seg 臂已否"：**seg 臂在所有读到的格上都没被触发过**（c3 是 fp16，c8 被 `gate322` 关 probe，
c2 若 `n<256` 也不进），所以**这条轴仍是"未测"**，不是"已闭"。
''')
io.open(p, 'wb').write((t.rstrip('\n') + '\n' + sec[0]).encode('utf-8'))
print('FIRE appended', os.path.getsize(p))

# ---------- 3) v344 NOTES ----------
p = R + r'\ops\radius\v344-seggm-grid\NOTES.md'
t = io.open(p, 'rb').read().decode('utf-8')
assert 'sid ' not in t and '6aff5401' not in t
add = '''
## §6 第 145 炮读数（本包唯一一炮）

- **sid `6aff540185ad43bbe0223918`**，2026-11-20 **03:54:39**，8/8 `Pass`（`precision` 全 `1`）。
- 读数 µs `[47.554, 16.973, 2045.567, 12523.213, 10294.442, 9675.906, 59.044, 14.163]`；衍生均分 **15.96**（第 144 炮同口径 15.99）。

| 格 | 第 144 炮 | 本发 | 判决 |
|---|---|---|---|
| c3 | 2042.967 | **2045.567** | **预登记落空**：钩子要求 `!FP16`，而 **c3 是 fp16 臂**（见 §7） |
| c4 | 12646.850 | 12523.213 | 网格未动，漂移内 |
| c5 | 10340.127 | 10294.442 | 同上 |
| c6 | 9675.800 | 9675.906 | 同上（逐位级重合） |
| c1/c2/c7/c8 | — | 1.03/0.99/1.04/1.05× | 漂移内 |

## §7 这一发真正买到的东西

1. **三个 API 存在**：`CompareScalar`/`GatherMask`/`CreateVecIndex` 在判题机 CANN 上编过 ⇒ g5 的格内向量扫解锁。
2. **c3 是 fp16 臂，不是 `seg` 标量臂**（我会错了一处）：铁证 `v331-2dtile-fp32/NOTES.md:210` 记着
   "c3 2589.167 → 2294.123 是第 140 炮加 fp16 臂的当发兑现"，`v328-vecgate-fp16/NOTES.md:168` 直接写"c3（fp16 d3）"。
   ⇒ `RadiusGridScan` 的门 `!FP16` 才是 c3 停在 37.98× 的真因；本包对 c3 是**构造性 no-op**。
3. **`seg` 臂仍未被测到**（c3 是 fp16、c8 被 `gate322` 关 probe、c2 若 `n<256` 也不进）
   ⇒ 这条轴的状态是**未测**，不是**已闭**。本包的 `RadiusVecSegScan` 保留在树里，等一个真能触发的用例。
'''
io.open(p, 'wb').write((t.rstrip('\n') + '\n' + add).encode('utf-8'))
print('v344 NOTES', os.path.getsize(p), 'CRLF', io.open(p,'rb').read().count(b'\r\n'))
