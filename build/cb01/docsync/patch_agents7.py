import io, os, sys

AP = 'build/overnight/ARCHIVE_AGENTS_20261126.md'
P = 'AGENTS.md'

a = io.open(AP, encoding='utf-8', newline='').read()
t = io.open(P, encoding='utf-8', newline='').read()
print('before: %d B, lines %d' % (os.path.getsize(P), t.count('\n')))
E = []

def rep(old, new, tag):
    global t
    n = t.count(old)
    if n != 1:
        print('FAIL %s count=%d' % (tag, n)); sys.exit(1)
    E.append((tag, len(new.encode('utf-8')) - len(old.encode('utf-8'))))
    t = t.replace(old, new, 1)

OLD_INSTR = u"""## 🔓 仪器现状（2026-11-23 实测）

| 工具 | 状态 | 说明 |
|---|---|---|
| `python -B build\\_suite_vec.py <包名>` | ✅ | 唯一定日门禁：A 列（标量链）/ B 列（向量臂）逐字节对拍，**29 用例**。**只证语义。** |
| `python tools\\cannjudge.py submit \\| query` | ✅ | 发炮与读数。**`latest` / `me` 已坏，别用。** |
| `python -B build\\_read_compile_msg.py <sid>` | ✅ | 🟢 **判题机编译日志**（2026-11-25 打通）。**`query` 不打印 `result[i].msg` ⇒ 编译失败时 `query` 只说"Compile Error"，别据此说平台不给日志。** |
| `python -B build\\_read_shot.py` | ✅ | 官方 `tbest` + 逐格分 + 衍生均分 |
| `python tools\\shots_verify.py` | ✅ | 台账三要素（现 316/316） |
| `build\\_devlab.py ping` | ⛔ | 本机无 NPU/CANN ⇒ 恒 `ERROR: 'data'`；**编译 / OUTBIN 对拍 / median A-B 全部不可用** |
| `build/research/2dtile/shim2dt.h` | ⚠️ | 自写 shim，真语义但**无排序模型** ⇒ PASS 对同步零信息 |

**没有本地 CANN 的后果（每次都要想起来）**：不能编译校验、不能实测。⇒ 一切 API 签名**逐字抄"本仓真机跑过的那一版"**；
`[VERIFIED]` 只留给判题机读数。
"""

NEW_INSTR = u"""## 🔓 仪器现状（2026-11-23 实测；完整工具表见 §7，本处只留"能不能用"）

✅ `_suite_vec.py`（唯一定日门禁，29 用例，**只证语义**）、`cannjudge.py submit|query`（`latest`/`me` 已坏）、`_read_compile_msg.py`、`_read_shot.py`、`shots_verify.py`（316/316）；
⛔ `_devlab.py ping`（本机无 NPU/CANN ⇒ 恒 `ERROR: 'data'`）、`shim2dt.h`（真语义但**无排序模型** ⇒ PASS 对同步零信息）⇒ **不能编译校验、不能实测**：API 签名**逐字抄"本仓真机跑过的那一版"**，`[VERIFIED]` 只留给判题机读数。
"""

OLD_NEXT_STEPS_HEAD = u"""## 🎯 下一步（按 11-23 11:48 反证审计排，**不许再排成"只打 ms 三格"**）

审计给出的复核顺序（**不提交平台**，先在本机把能证的证掉）：

1. **复测 `v534` 的 `n` 分箱**（同一份输入、跑时间轮），确认 c4/c5/c6 的 `n` 区间在当前内核与当前判题数据上可重复。
   不复测就不许拿 `64–96 KB` / `228–256 KB` 做设计输入。
2. **联合约束**：用 `v438` 的扫描块数/命中数 × `v534` 的 `n` 区间，检查 c4/c5/c6 的候选密度是否自洽。
3. **写 query-tile 向量探针**（只改查询内层，保留现在的 x tile 外层，**先不叠空间索引**）：
   一个 query tile 对同一 x block 同时算多个 y，逐查询计数器维护 first-K，最后按查询写槽。
   必过逐字节对拍：fp32 / fp16 / D=2 / D=3 / `r=0` / 全命中 / 全不中 / `ignore_same_index` 开与关。
4. **三种内层对比**：现状逐查询标量 × query-tile 向量化 × 查询侧 CSR + 向量化候选。
   只有第 2/3 种在**与判题形状一致的 fixture** 上形成**量级**收益，才动判题额度。
5. Cube 只在 1–4 都解释不了 c4/c5/c6 时，才做 **FixPipe 有效带宽探针**（先测后写）。

**判据没变**：预期均分增益 > +0.5 才发；每步都要过 `_suite_vec`（29 用例）且保持 8/8 Pass。
**⚠️ 2026-11-25 撤销旧提醒**：原文写的「四个 µs 格已在结构地板、剩余空间在噪声里、单发读不出，别再指望」
**是错的，已作废**——那个"地板"只在 c1 上量过（§0.1 顶部），而且读数重复性实测 c1 ±0.05 / c2 ±0.18 / c7 ±0.15 / c8 ±0.05 µs。
**四个 µs 格仍然是我们最落后的地方**（1.6~1.8×，而 ms 格 3~7×），用户明确要求**大格小格一律平等对待**，
所以**小格必须继续派活**：现在的门槛是按"每查询一次 V→S"这个结构算出来的（1240 cycle vs 对手 44 cycle），
**那是实现方式的价格，不是机器的价格**。
"""

NEW_NEXT_STEPS = u"""## 🎯 下一步（11-23 审计口径，**已被下面「2026-11-25 当前战线」覆盖**；五步原文见 [`ARCHIVE_AGENTS_20261126.md`](build/overnight/ARCHIVE_AGENTS_20261126.md) §下一步）

复核顺序（**不提交平台**）：① 复测 `v534` 的 `n` 分箱（不复测不许拿 `64–96 KB`/`228–256 KB` 做设计输入）→ ② 用 `v438` 块数/命中数 × 该区间核 c4/c5/c6 候选密度自洽 → ③ query-tile 向量探针（只改查询内层、先不叠空间索引，必过 fp32/fp16 × D=2/3 × `r=0`/全命中/全不中/`ign` 开与关逐字节对拍）→ ④ 三种内层对比（现状标量 × query-tile 向量化 × 查询侧 CSR）→ ⑤ Cube/FixPipe 探针只在 1–4 都解释不了时做。
**判据没变**：预期均分增益 > +0.5 才发；每步过 `_suite_vec`（29 用例）、保持 8/8 Pass。
**⚠️ 2026-11-25 撤销旧提醒**：「四个 µs 格已在结构地板、剩余空间在噪声里、单发读不出，别再指望」**是错的、已作废**（那个"地板"只在 c1 上量过，§0.1 顶部）；重复性实测 c1 ±0.05 / c2 ±0.18 / c7 ±0.15 / c8 ±0.05 µs。
**四个 µs 格仍是最落后的地方**（1.6~1.8×，ms 格 3~7×），用户要求**大小格一律平等** ⇒ 小格必须继续派活：现在的门槛（每查询一次 V→S，1240 cycle vs 对手 44）**是实现方式的价格，不是机器的价格**。
"""

rep(OLD_INSTR, NEW_INSTR, 'R1-instr')
rep(OLD_NEXT_STEPS_HEAD, NEW_NEXT_STEPS, 'R2-next')

ADD = u"""
---

## 仪器现状表（原文，搬出）

""" + OLD_INSTR.replace(u'## 🔓 仪器现状（2026-11-23 实测）', u'### §仪器现状') + u"""
---

## 下一步五步（原文，搬出；已被 2026-11-25「当前战线」覆盖）

""" + OLD_NEXT_STEPS_HEAD.replace(u'## 🎯 下一步（按 11-23 11:48 反证审计排，**不许再排成"只打 ms 三格"**）', u'### §下一步')

with io.open(AP, 'w', encoding='utf-8', newline='\n') as f:
    f.write(a + ADD)
with io.open(P, 'w', encoding='utf-8', newline='\n') as f:
    f.write(t)
b1 = os.path.getsize(P)
print('after : %d B, lines %d, vs 63000 = %+d ; archive %d B'
      % (b1, t.count('\n'), b1 - 63000, os.path.getsize(AP)))
for tag, d in E:
    print('  %-10s %+6d B' % (tag, d))
