# -*- coding: utf-8 -*-
"""Append §63.15: lchain lineage, the al-gate that decides which cells can interlace."""
import io, hashlib

P = 'FACTS.md'
txt = io.open(P, encoding='utf-8', newline='').read()
n0 = len(txt.encode('utf-8'))
assert n0 > 484000, n0
assert '\r' not in txt
assert '## §63.15' not in txt

NEW = '''
### §63.15 ★★★ `lchain` 的准入是 `al`，而 `al` 把八格劈成了两半 —— 顺带解开 `v1540-c6frame` 为什么存在

**起因**：我要判断 `v1540-c6frame` 能不能直接叠到 `v1483` 上，于是把它与 `v940` 做了完整 diff。
**第一个结论是否定的，而且是一条必须写死的血统事实。**

#### （1）血统事实：`v1540-c6frame` **不是**一个 9 行的 `bool` 包

它的 diff 有 **193 个 hunk 行、+150 行**，而且整段复制了 `v1440-lchain`（`(A)` 算子轮转 / `(B)` 掩码压实 / `(C)` 取出写回，含
`LMAXH = 4`、`perQF`、`wslot = min(WSLOT, nqMax*kk)`、`ubBase` 取代 `ubEnd` 的整套改法）。逐字：

```
const bool c6Frame = ((DD == 2) && (!FP16) && (a.k < 64) && (NB <= 512));
...
if (((!segGate) || c6Frame) && (after < budget) && (perQF > 0u)) { ...求 Lmax... }
...
if (segGate && (!c6Frame)) {   // 原路逐查询串行
```

⇒ **`v1540-c6frame` = `v1440-lchain` + 一个 `c6Frame` 布尔（两个读点必须同真同假）。**
⇒ **`v1483` 与 `v1540-c6frame` 都含 `lchain` ⇒ 它们不能相加**，相加 = 重复。`v1480-stack1` 当年之所以能"30/30 全加性"，
是因为它叠的是 `lchain`+`gmask`+`rowseg`+`qyplane` 四条**互不相同**的；而 `v1540` 是在 `lchain` 之上再加一条新机制。
⇒ **正确的旗舰合成式是** `v1483`（`lchain`+`gmask`+`rowseg`，三个已单独证过）+ `c6Frame`（唯一未发过的机制）
= 一个完全符合"一炮最多一个未证机制"的包。**`v1483` + `v1540` 是错的组合式。**

#### （2）`lchain` 的收益 = 摊一条 730 cycle 的**依赖串**

`v1440-lchain` 的 (A) 段逐字：

```
for (int o = 0; o < ((DD == 3) ? 8 : 5); ++o) {
    for (int t = 0; t < nf; ++t) { ...一条 op... }
}
```

链内次序 `Adds → Mul → Adds → Mul → Add → (Adds → Mul → Add)` —— **一条纯依赖串**，每条 op 的时延 ≈73 cycle。
而 µs 四格的账本里那一段逐字是：

> **op 段 `730`（D=3，10 ops）/ `511`（D=2）**

**`10 × 73 = 730`，`7 × 73 = 511`，两格都严丝合缝。**
⇒ **那 730 不是吞吐价，是一条 730 cycle 的依赖链的时延价。**（D=3 的 8 条在 (A) 段、2 条是 (B) 段的 `CompareScalar` + `GatherMask`。）
⇒ **`lchain` 的全部价值 = 把这个时延价压向 `730 / nf`**（`nf` = 交错帧宽 = 同时推进的独立查询链数）。
⇒ **`nf = 4` ⇒ 省约 550 cycle/查询。** 而 µs 四格的机身分解逐字是 `1109 = 730 + 219 + 160` ⇒ **730 是机身里最大的一项。**

#### （3）★★★ 关键结构事实：`capAl = 2048 / al`，所以 `al` 决定一切

`v1440-lchain` 的帧宽有两个上界，逐字：

```
const int32_t capL0 = (al > 0) ? (int32_t)(2048 / al) : (int32_t)LMAXH;
int32_t capAl = (capL0 < 1) ? 1 : capL0;
if (capAl > (int32_t)Lmax) { capAl = (int32_t)Lmax; }
```

⇒ **`nf ≤ 2048 / al`。代入各格的 `al`（= 该格的 slab lane 数，受 `NB` 与该格 `n` 双重约束）：**

| 格 | 进哪条臂 | `al` 上限 | **`capL0 = 2048/al`** | **`lchain` 能不能跑** |
|---|---|---|---|---|
| **c1** | grid（`!segGate`，`m=75`） | ≤ 448（`n=448`） | **4** | ✅ |
| **c2** | grid（`!segGate`，`m=20`） | ≤ 448 | **4** | ✅ |
| **c7** | grid（`!segGate`） | ≤ 448 | **4** | ✅ |
| **c8** | grid（`!segGate`） | ≤ 448 | **4** | ✅ |
| **c6** | grid（`m=52 028 ⇒ segGate 真`） | ≤ 512（`NB=512`） | **4** | ✅ **但必须靠 `c6Frame` 把门撬开** |
| **c3** | grid（`segGate` 真） | 可到 2048（`NB=2048`） | **1** | ❌ 死 |
| **c4** | **cells 臂**（`RadiusQueryCells`） | — | — | ❌ 结构上进不了 `RadiusGridScan` |
| **c5** | **cells 臂** | — | — | ❌ 同上 |

⇒ **`lchain` 服务 5 格（c1/c2/c6/c7/c8），结构性不服务 3 格（c3/c4/c5）。**
⇒ **`c6Frame` 这个布尔的存在被完全解释清楚了**：c6 的 `segGate` 恒真（每核 1301×16 = 20 816 > 4096），
而 `segGate` 只是"每核查询多不多"的**代理量**，与"帧交错装不装得下"无关。c6 的 `al ≤ 512` ⇒ `capL0 = 4` ⇒ **它本该能跑**，
只是被 `segGate` 误挡。`c6Frame = (DD==2 && !FP16 && k<64 && NB<=512)` **就是把这一个形状单独放进来的补丁。**

> ⚠️ **同一个道理反问：c3 被挡是真挡还是误挡？** c3 的 `al` 有事可到 2048 ⇒ `capL0 = 1` ⇒ **真挡，不是误挡**。
> 但 `al` 是 tiling 给的（`min(NB, 该 slab 剩余点数)`），c3 的 `n ≈ 16 384 > NB = 2048` ⇒ 满 slab 恒 2048 ⇒ `capL0` 恒 1。
> ⇒ **c3 要吃到 `lchain`，必须先让它的小 slab 变宽（`al ≤ 1024`），而那是 `NB` 的事，且 `NB` 已被 `v659/v663` 证明"放大赢、缩小输"。**
> ⇒ **c3 不立项。这条我判死了，理由与"慢"无关，是 `al` 与 `NB` 的耦合。**

#### （4）由此产生的量级判断（★ 上限，不是预测）

`nf = 4` 时 op 段 `730 → 183`，机身 `1109 → 562`。若机身之外的部分（启动 `t0(B) = 3.466 + 0.0812·B`、prep、尾）不动，
则 **µs 四格有约 50% 的机身缩减空间**。而 `tbest / 我们` 是：

| 格 | 我们 | `tbest` | 比值 | 要打平需砍 |
|---|---|---|---|---|
| c1 | `8.850` | `5.130` | 1.725× | **42.0%** |
| c2 | `7.240` | `4.527` | 1.599× | **37.5%** |
| c7 | `8.983` | `5.197` | 1.729× | **42.1%** |
| c8 | `7.297` | `4.660` | 1.566× | **36.2%** |

⇒ **"机身砍一半"与"打平 `tbest`"在量级上正好相当。** 这是本项目第一次出现一个**量级上对得上**的 µs 四格机制。
**但我不把它当预测**：`nf` 是否真到 4 取决于 `Lmax` 的 UB 余量与"该核剩余未扫查询数"，两者都没量过；
而且 `lchain` 只压 op 段时延，`GatherMask`/`CompareScalar` 的依赖、屏障、`RadiusPut2` 的标量写回都不在里面。
⇒ **正确表述：`lchain` 是第一个"上限与 `tbest` 缺口同量级"的 µs 四格机制。** 兑现多少，看 `nf` 的实际值。

#### （5）三条操作纪律

1. **任何 `lchain` 类机制的 `NOTES.md` 必须给出逐格准入表**：`segGate` / `ubBase` / `wslot` / `after` / `perQF` /
   `room` / `fit` / `Lmax` / `capL0 = 2048/al` / **`nf` 实际值**。`nf ≤ 1` 的格子，收益记 **0**，
   并且**必须从预期增益里扣掉**，不许把 `v1480` 的"30/30 全加性"直接搬过来——那是在 `v1032_pc.py` 的用例上量的，
   **与判题形状的 `al` 未必同值**。（这是 `AGENTS §9 ⑳` 那个坑的第三例候选：`v1231-idrow` 只真跑 2 条、`v1290-qtile8` 触发 0 次。）
2. **`v1483` 与 `v1540-c6frame` 不许合并成一个包。** 相加 = 重复 `lchain`。正确合成式是
   `v1483` + `c6Frame` 那一个布尔（`c6Frame` 是**唯一未发过**的机制 ⇒ 符合"一炮最多一个未证机制"）。
3. **`c3` 与 `lchain` 无缘，别再试。** 理由不是"慢"，是 `al ≈ NB = 2048 ⇒ capL0 = 1` 恒成立，
   而放宽 `al` 要动 `NB`，`NB` 的方向已被 `v659`（4096 赢）/ `v381`（512 输）双发钉死。
'''

out = txt + NEW
assert out.encode('utf-8').count(b'\r\n') == 0
io.open(P, 'w', encoding='utf-8', newline='\n').write(out)
chk = io.open(P, encoding='utf-8', newline='').read()
n1 = len(chk.encode('utf-8'))
print('FACTS %d -> %d B (%+d)  lines %d -> %d' % (n0, n1, n1 - n0, txt.count('\n'), chk.count('\n')))
print('md5', hashlib.md5(chk.encode('utf-8')).hexdigest().upper())
print('CRLF', chk.encode('utf-8').count(b'\r\n'),
      'ctrl', len([c for c in chk if ord(c) < 0x20 and c not in '\n\t']))
