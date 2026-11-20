# -*- coding: utf-8 -*-
"""把第 152 炮（`v354-al256`）的实测结果写进两处正本：
  ① `ops/radius/v354-al256/NOTES.md`（包内补 §5 门禁 / §6 真机读数，只写**自己那一炮**的 sid）；
  ② `build/overnight/QUEUE_1120.md`（补 §7.10.13：152 炮判决 + 153 炮预登记）。
"""
import io, sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = r'D:\cann_gcc_2026_mfg'

V354 = r'''## §5 门禁

- `tools/pre_submit.py ops/radius/v354-al256 --base ops/radius/v351-gm-inplace` ⇒ **PASS**（S1–S6 全绿，
  S3 只变 2 个文件 = `NOTES.md` + `op_kernel/radius.cpp`，S6 语义格未变）。
- `build/_syn342.py` ⇒ `rc=0  core=57633 B  tu=84691 B`，输出里 `error` 行 = 0（**只证明语法**：
  这个脚本用本仓自写的 shim，本地没有任何 CANN 头）。
- `build/_v354_layout.py` **独立复算**（不读 kernel 的中间变量，只按 14 处 `cur = …` 逐行推）：
  全部 14 个槽起点 ≡ 0 (mod 256)，UB 峰值 74752 / 92672 B。

## §6 真机读数（本包唯一一炮）

**第 152 炮**：sid `6aff7e8185ad43bbe052277b`，`06:56:01`，状态串 `PPESSSSS`。

| 用例 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---|---|---|---|---|---|---|---|
| 判题 | Pass | Pass | **Runtime Error** | Skipped | Skipped | Skipped | Skipped | Skipped |
| µs | 44.497 | 16.077 | — | — | — | — | — | — |

`c3` 报 `ACL error 507035`（`returncode=2`，vector core exception），与第 147/148/149/150 炮**同一个读数**。

## §7 判决：本包要证的东西**被证伪了**，但它换来一条硬结论

本包的唯一变量是「UB 槽位起点 64 B → **256 B** 取整」，赌的是官方同题 kernel L15 那句
`// CompareScalar function requires 256B alignment.`。**结果：照样崩。**

⇒ **「`CompareScalar` 的 src/dst 必须 256 B 对齐」这个定罪作废**（已在 `AGENTS.md` §0 顶部块里撤销，
那里同时记着六发连崩的完整表）。连带作废：`v353-bigmk`（它的立论就是「掩码落点大小影响对齐」）
**不要再发**。

本包仍缴获两条：① c1 `44.497` / c2 `16.077` 相对第 144 炮 `46.247` / `17.203` 是 **−3.8% / −6.5%**，
都在仪器噪声带内 ⇒ **把整个 UB 布局按 256 B 重排没有伤到别的臂**（说明布局纪律本身无害，只是无用）；
② 六发连崩把嫌疑人压缩到**只剩一个**（`CompareScalar`），第 153 炮 `v355-mkword-novec` 就是那最后一步二分。
'''

QUEUE = r'''
### 7.10.13 第 152 炮实测 + 第 153 炮预登记（2026-11-20 07:0x）

#### 第 152 炮 `v354-al256`：**崩了，而且这次崩得有信息量**

sid `6aff7e8185ad43bbe052277b`，`06:56:01`，`PPESSSSS`：c1 `44.497` **Pass**、c2 `16.077` **Pass**、
c3 **Runtime Error `507035`**、c4–c8 Skipped。

本包唯一变量 = 14 处槽位起点 `(cur + X + 63u) & ~63u` → `(cur + X + 255u) & ~255u`
（`build/_v354_layout.py` 独立复算：全部 14 个槽起点 ≡ 0 mod 256）。赌的是官方同题 kernel L15
`// CompareScalar function requires 256B alignment.`

⇒ **「`CompareScalar` 要 256 B 对齐」证伪**（`AGENTS.md` §0 已撤销该定罪）；`v353-bigmk` 立论同源，**作废不发**。
⇒ 顺带缴获：c1/c2 相对第 144 炮 `46.247`/`17.203` 是 **−3.8% / −6.5%**（噪声带内）
⇒ **把整个 UB 布局按 256 B 重排没有伤到别的臂**，布局纪律无害、只是无用。

#### 六发连崩的净结果：嫌疑人只剩一个

| 炮 | 包 | 相对上一发新增的变量 | c3 |
|---|---|---|---|
| 147 | `v340-gridgm` | `CompareScalar`+`GatherMask`+`CreateVecIndex` | `507035` |
| 148 | `v342-densenb2048` | NB 3840/4864 | `507035` |
| 149 | `v350-noprobe1` | 删探针 | `507035` |
| 150 | `v351-gm-inplace` | `GatherMask` 就地 | `507035` |
| 151 | `v354-al256` | 槽位 256 B | `507035` |

两条轴已被**双向**排除：`GatherMask` 的 `dst`/`src0` 同址与否（两向都崩）、UB 槽位 64 B 与 256 B（都崩）；
掩码缓冲 288 B 已 ≥ 2048 bit 所需的 256 B ⇒「量不够」也排除。

> ⛔ **另一个前提同时作废**：「`v344` 是压实模板、真机证过」。`v344/NOTES.md` §7.3 自己写着
> 「`seg` 臂仍未被测到」；它的钩子合取式（`!FP16 && a.seg && a.probe && n>=256 && xbe>xb`）**每一格都踩不上**
> ⇒ 它的 8/8 对 `CompareScalar`/`GatherMask` **零证明力**。`v332` L562 也自认「`CreateVecIndex` 无处可验」。

#### 第 153 炮预登记：`v355-mkword-novec`（md5 `9614A3F9E9C8989C5FA625209D223F81`，93062 B）

血统 `v352-maskword`（`GatherMask` 已整块摘掉，压实改成「标量扫 32 位掩码字 + 按位展开」）
\+ **只删顶层 `CreateVecIndex` 一行**（`GatherMask` 一走，它的恒等表 `ixs` 就没有消费者 = 纯死代码）。
⇒ 内层剩下的**全部**是第 144 炮 8/8 验过的形态（`DataCopy`/`Gather`/`Duplicate`/`Adds·Mul·Add`/`SetValue`/`GetValue`），
**唯一未证的只剩 `CompareScalar`**。门禁 PASS（S3 只动 2 个文件）、`_syn342.py` `rc=0`。

| c3 读数 | 判决 | 下一发 |
|---|---|---|
| 仍 `507035` | **`CompareScalar` 定罪** | 稠密族**封板**；回 `v332` 引擎，改打 §7.10.11 的**写盘成分**（`DataCopyPad` 整段写） |
| `Pass` | 稠密扫首次跑通；`CreateVecIndex`/`GatherMask` 一并脱罪 | 逐格与 §7.10.12 的 k 表对账（k≤0.2 ⇒ +5 分档），并**逐格**报 `t/tbest` 绝对变化 |
| `Wrong Answer` | 不崩但语义错 | 只翻 `V352_LSB` 0/1（掩码位序），单变量再发 |

**必须同时读的三条**（写在这里防止事后改口）：
1. c1/c2 要留在 `44–50` / `13–20 µs`（本包对它们是构造性 no-op）；漂 >±10% 则本发归因失效，先重发同字节包测噪声；
2. 若 c3 `Pass` 而 c3–c6 的 `k ≈ 1.0`（没变快）⇒ **不是稠密臂无用**，是 §7.10.11 说的写盘成分主导
   （`RadiusPut` 的 `m·K` 次标量 int64 GM 写 + 每槽 4 次区间比较，本包一字未动）；
3. 掩码字扫描本身**可能比 v332 的 0.2n 标量复核更贵**（命中率 ~0.2 ⇒ 几乎每个 32 位字都非零 ⇒ 位展开要跑满 n）。
   所以即便 c3 `Pass`，也要先看实测 k，**不许拿"换掉了 `GatherMask`"当提速的证据**。
'''

p = ROOT + r'\ops\radius\v354-al256\NOTES.md'
s = io.open(p, encoding='utf-8', newline='').read()
assert '\r' not in s
assert '6aff7e8185ad43bbe052277b' not in s, '已写过，别重复追加'
s = s.rstrip('\n') + '\n\n' + V354
io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('v354 NOTES  %d B' % len(s.encode('utf-8')))

q = ROOT + r'\build\overnight\QUEUE_1120.md'
t = io.open(q, encoding='utf-8', newline='').read()
assert '\r' not in t
assert '7.10.13' not in t, '已写过，别重复追加'
t = t.rstrip('\n') + '\n' + QUEUE
ctrl = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
assert not ctrl, 'ctrl %r' % ctrl[:8]
io.open(q, 'w', encoding='utf-8', newline='\n').write(t)
print('QUEUE_1120   %d B' % len(t.encode('utf-8')))
