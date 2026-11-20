# -*- coding: utf-8 -*-
"""生成 `v360-lown`：把稠密臂（`RadiusGridScan`）的**进臂门限**从 `n >= GRID_NB(2048)` 降到 `n >= 256`。

唯一变量 = 路由门限。稠密臂本体、门控臂本体、写端、UB 布局**一字不动**。
目标格：c1（`t/tbest` 6.60×，走 `RadiusVecGateScan` 的标量复核）以及任何
`!FP16 && !seg && 256 <= n < 2048` 的格（c2/c8 若满足条件也会一起进）。
"""
import io
import os
import hashlib

SRC = r'D:\cann_gcc_2026_mfg\ops\radius\v358-gmask'
DST = r'D:\cann_gcc_2026_mfg\ops\radius\v360-lown'
BASE = 'v358-gmask'
assert os.path.isdir(SRC)

os.makedirs(DST, exist_ok=True)
_n = 0
for root, _d, _f in os.walk(SRC):
    for fn in _f:
        s = os.path.join(root, fn)
        d = os.path.join(DST, os.path.relpath(s, SRC))
        os.makedirs(os.path.dirname(d), exist_ok=True)
        with io.open(s, 'rb') as fh:
            b = fh.read()
        with io.open(d, 'wb') as fh:
            fh.write(b)
        _n += 1
print('copied %d files from %s' % (_n, BASE))

kp = os.path.join(DST, 'op_kernel', 'radius.cpp')
t = io.open(kp, encoding='utf-8', newline='').read()
n0 = len(t.encode('utf-8'))

# ---- 唯一改动：门限 2048 -> 256 ----
OLD_C = 'if (a.n >= GRID_NB) {'
NEW_C = 'if (a.n >= 256) {   // [v360] 门限 2048 -> 256：稠密臂每元素 0.156 cycle，门控臂标量复核每点约 40 cycle'
DONE_C = 'if (a.n >= 256) {   // [v360]'
if DONE_C in t:
    print('已打过补丁（幂等）')
else:
    assert t.count(OLD_C) == 1, t.count(OLD_C)
    t = t.replace(OLD_C, NEW_C)

OLD_M = """        // [v332] 先试网格桶分块扫描（fp32 · 单批 · n ≥ 2048）；它自判"不划算"就交回门控全扫。
        //   门控（n ≥ 2048）之外的一切输入 —— fp16 / 多批 / 小 n —— 走的还是 v327 原路，一个字不动。"""
NEW_M = """        // [v332] 网格桶分块扫描（fp32 · 单批）；静态闸（UB 预算 188 KB）不过就交回门控全扫。
        // [v360] 进臂门限从 `n >= GRID_NB(2048)` 降到 `n >= 256`：第 153 炮把压实换成 GatherMask 之后，
        //   稠密臂的每元素成本 ≈ 0.156 cycle（10 条向量指令 / 64 lane），而门控臂的"64 点块内逐点标量复核"
        //   每点约 40 cycle（GM 重读 + 4 次范围判断 + 2 次 int64 写）⇒ **差两个数量级**。
        //   而门控臂的裁剪是按 64 点块的：块内命中率 = 64·(球体积/域体积)，D=3 均匀数据下 ≈ 12.5%
        //   ⇒ 要让稠密臂更慢需要 ≥99.6% 的块被跳过，均匀随机数据下不可能 ⇒ 降门限是**结构性划算**的。
        //   `n < 256` 仍走门控臂（搬一次块的固定开销不划算），fp16 / 多批仍走原路。"""
if OLD_M in t:
    t = t.replace(OLD_M, NEW_M)

assert '\r' not in t
assert not [c for c in t if ord(c) < 0x20 and c not in '\n\t']
assert 'PRINTF' not in t and 'getenv' not in t
with io.open(kp, 'w', encoding='utf-8', newline='\n') as f:
    f.write(t)
md5 = hashlib.md5(t.encode('utf-8')).hexdigest().upper()
print('kernel %d B -> %d B  md5 %s' % (n0, len(t.encode('utf-8')), md5))
assert t.count('a.n >= 256') >= 2

NOTES = u"""# v360-lown —— 第 154 炮：稠密臂进臂门限 `n >= 2048` → `n >= 256`

## §1 血统与唯一变量
基线 = `__BASE__`（第 153 炮，真机 8/8）。本发**只改一行路由条件**：
```cpp
if (a.n >= GRID_NB) {          // GRID_NB = 2048
if (a.n >= 256) {              // [v360]
```
稠密臂本体、门控臂本体、写端 `RadiusPut`、UB 布局、`n < 256` 的兜底路径**一字不动**。

## §2 为什么门限该降（结构性，不是调参）
第 153 炮把压实从「标量扫掩码字」换成 `GatherMask` 之后，稠密臂的每元素成本降到约
**0.156 cycle**（每块 9–10 条向量指令 ÷ 64 lane/cycle）。
而门控臂（`RadiusVecGateScan`）的代价是「64 点块内**逐点标量复核**」：`RadiusDist2` 从 GM 重读 3 个分量 +
`RadiusPut` 每槽 4 次范围判断 + 2 次 int64 GM 写 ⇒ 每点约 **40 cycle**。**两者差两个数量级。**

于是唯一的问题是"门控裁剪能把工作量砍掉多少"。门是**按 64 点块**开的，块内命中率
= `64 × (4/3)πr³ / 域体积`。均匀随机数据、`r = 1`、域边长 ≈ 12.9 时：
- D = 3：`64 × 4.19/2147 ≈ 0.125` ⇒ 87.5% 的块被跳过；
- D = 2：`64 × 3.14/166 ≈ 1.21 > 1` ⇒ **一块都跳不掉**。

即使按最有利的 D=3 算，也要 **99.6% 的块被跳过**稠密臂才更慢 —— 而 87.5% 是它的上限结构
（再稀疏就得 `r` 更小，那时命中更少、`n` 更大，`M·n` 反而更大）。⇒ **降门限在结构上划算。**

## §3 预期（发前登记）
- 全 8 格 **Pass**。
- **c1 大降**（`n₁ < 2048` 是硬事实：c1 在第 152→153 炮两次稠密臂大改中几乎不动 ⇒ 它没进稠密臂；
  而进臂门限就是 `n >= 2048`）。预估 46.8 µs → 8–20 µs，即 `t/tbest` 6.60× → 1.1–2.8×。
- c2 / c8：若它们是 `!FP16 && !seg && 256 <= n < 2048`，同样进臂 ⇒ 也可能大降；否则 no-op。
- c3–c6：**构造性 no-op**（它们本来就在臂内），必须留在 94.7 / 1569 / 1022 / 602 µs 附近（漂 >±10% ⇒ 归因失效）。
- c7：fp16，不进本臂 ⇒ 构造性 no-op，留在 61.0 µs 附近。

## §4 风险
1. `n < 2048` 时稠密臂只有**一个尾块**，`valid/al` 走的都是 c3–c6 已经踩过的尾块路径 ⇒ 不是新代码。
2. 稠密臂有一次性的 `ixs` 恒等表（2048 次标量 `SetValue`）与 `ix` 字节偏移表 ⇒ 固定开销。
   若这个固定开销 > 30 µs，c1 反而会变慢 —— 但那同时意味着 **c3 的 94.7 µs 里有 ≥30 µs 是造表**，
   下一发直接打它。**两种结果都给出可执行的下一步。**
3. 若某格 `M` 极大而 `n` 很小（例如 `m = 125000, n = 300`），稠密臂要扫 `m·n = 3.75e7` 元素
   ⇒ 40 核 × 0.156 cycle ⇒ 147 µs，可能比门控臂慢。**这是本发唯一可能变负的方向**，
   但均匀随机数据下 D=3 的块跳率只有 87.5%，门控臂在那个 shape 上要 `0.125·3.75e7 × 40 cycle`
   = 1.9e8 cycle ⇒ 远比 147 µs 慢 ⇒ 仍应划算。

## §5 读法（判决表）
| 读数 | 判决 | 下一步 |
|---|---|---|
| 8/8 Pass 且 c1 降 ≥2× | 标量复核是 c1 的病 | 同样手段打 c7（fp16 臂需要 Cast 版稠密臂） |
| 8/8 Pass 但 c1 不动 | c1 的 `n` 其实 ≥ 2048 或另有门 | 查 `a.qblk`/`seg` 的实际取值，改打 c7 |
| c1 变慢但不超 1.3× | 固定造表开销占主导 | 下一发专打 `ixs`/`ix` 造表（向量化或缩小 NB） |
| c1 变慢 > 1.3× | 该 shape 上 `M·n` 极大 | 加回按 `m·n` 的工作量门限（`m*n >= X` 才进臂） |
| 任一格 WA | 小 n 下稠密臂有漏命中 | 退回 2048 门限，此路封闭 |

## §6 附注
diff 只有 1 行条件 + 注释。`n < 256` / fp16 / 多批 三条路完全不变，是天然的对照组。
"""
NOTES = NOTES.replace('__BASE__', BASE)
with io.open(os.path.join(DST, 'NOTES.md'), 'w', encoding='utf-8', newline='\n') as f:
    f.write(NOTES)
rp = os.path.join(DST, 'README.md')
r = io.open(rp, encoding='utf-8', newline='').read()
if not r.startswith('# v360-lown'):
    r = (u'# v360-lown\n\n> 血统 = `' + BASE + u'`。唯一变量：稠密臂进臂门限 `n >= 2048` → `n >= 256`。\n\n') + r
with io.open(rp, 'w', encoding='utf-8', newline='\n') as f:
    f.write(r)
print('NOTES %d B' % len(NOTES.encode('utf-8')))
print('OK 产出:', DST)
