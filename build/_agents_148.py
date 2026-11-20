# -*- coding: utf-8 -*-
"""AGENTS.md 顶部现状块更新（第二版：净增压到 0 附近）。

腾地方：删掉已过时的「相对第 140 炮」行（那列信息在 QUEUE §7.x 与台账里都有）。
预算守卫：写盘前文件必须 <= 65230 B。
"""
import io, sys
sys.stdout.reconfigure(encoding='utf-8')
P = r'D:\cann_gcc_2026_mfg\AGENTS.md'
t = io.open(P, encoding='utf-8', newline='').read()
before = len(t.encode('utf-8'))
assert '\r' not in t

REPL = []

REPL.append((
    '## 0. 一句话现状（**2026-11-20 05:10：第 147 炮编译过、用例 3 读 `ACL error 507035`；05:24:55 发第 148 炮 `v342` 把块宽退回 2048；最佳有效读数仍是第 144 炮** —— 只读下面第一个 🚀 块）',
    '## 0. 一句话现状（**2026-11-20 05:33：147/148 两炮都崩在用例 3 的 `507035`（块宽 2048 也崩 ⇒ 块宽无罪）；05:55 发第 150 炮 `v350` 摘「探针 1」；最佳仍是第 144 炮** —— 只读下面第一个 🚀 块）',
))

REPL.append((
    '> # 🚀🚀🚀 2026-11-20 05:10 **最优仍是第 144 炮（v332，8/8）；第 147 炮编译过、用例 3 读 `507035`；第 148 炮 05:24:55 发 `v342`（块宽 2048）**',
    '> # 🚀🚀🚀 2026-11-20 05:33 **最优仍是第 144 炮（v332，8/8）；147/148 都崩在用例 3 的 `507035`（2048 也崩 ⇒ 块宽无罪）；第 150 炮 05:55 摘「探针 1」**',
))

REPL.append((
    '> 台账 **147 炮**（`shots_verify` ⇒ `OK 台账三要素: 147 / 147`）。',
    '> 台账 **148 炮**（`shots_verify` ⇒ `OK 台账三要素: 148 / 148`）。',
))

# 删过时行（腾预算）
REPL.append((
    '> | 相对第 140 炮 | 0.98× | 0.86× | 1.12× | **5.04×** | **5.00×** | **0.39×** | 0.97× | 1.01× |\n',
    '',
))

OLD4 = """> - **第 147 炮 = `v340-gridgm`**（md5 `556E254F…`，04:54:57）：**编译过** ⇒ `CreateVecIndex<int32_t>`/`GatherMask`/`CMPMODE::GT` 全由真机背书；但用例 3 读 **`ACL error 507035`**（vector core exception）⇒ 整表作废，c4–c8 无读数。
>   归因（v332→v340 全文件 diff 只落在 `RadiusGridScan`）：`GrdChunk<DD>::NB` 2048→4864/3840 ⇒ `Gather` 字节偏移 **46068 B > 已证 24564 B**、UB 164608 B。
> - **第 148 炮 = `v342-densenb2048`**（05:24:55 已武装，md5 `1363AE39…`，门禁 PASS）：v340 的**单一变量**回退，只把 `NB` 改回 2048 ⇒ UB 74176/92480 B、偏移 ≤ 24564 B。靶 **c3 / c4 / c5 / c6**。"""
NEW4 = """> - **147 / 148 两炮**都在**用例 3** 读 `ACL error 507035`（vector core exception），c4–c8 无读数；148（sid `6aff6928…`，05:24:56）只是把
>   `NB` 4864/3840 退回 **2048**（偏移 ≤ 24564 B、UB 74176/92480 B，与 8/8 的 v332 逐位同包线）**仍崩** ⇒ **块宽/偏移/UB 三者无罪**（147 的归因降级为未证实）。
> - **第 150 炮 = `v350-noprobe1`**（05:55:00 已武装，md5 `C23A613B…`，91402 B，门禁 PASS + 向量段真编译 `rc=0`）：只摘 `RadiusGridScan` 里
>   **进函数就无条件跑**的「探针 1」整块（46 行，含两次 `GatherMask`），其余逐字不动。靶 **c3 / c4 / c5 / c6**。"""
REPL.append((OLD4, NEW4))

REPL.append((
    '`CreateVecIndex`/`GatherMask` 的索引张量必须 `int32_t`，`Gather` 偏移表是 `uint32_t`，两者不能共用一张表。',
    '`CreateVecIndex`/`GatherMask` 索引张量 `int32_t`，`Gather` 偏移表 `uint32_t`。'
    '**`GatherMask` 唯一跑过的形态（v344 L1373）= in-place：`GatherMask(ix, ix, mk.ReinterpretCast<uint32_t>(), true, len, {1,1,0,0}, selv)`；`dst≠src` 与"另声明 uint32 句柄"都无真机背书。**',
))

REPL.append((
    '> 剩余额度约 **39 发**（11-20 已用 11 发：137–147；148 炮 05:24:55 已武装）。',
    '> 剩余额度约 **37 发**（11-20 已用 13 发：137–148；150 炮 05:55 已武装）。',
))

for old, new in REPL:
    n = t.count(old)
    assert n == 1, '锚点命中 %d 次: %r' % (n, old[:60])
    t = t.replace(old, new)

assert '\r' not in t
ctrl = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
assert not ctrl, '控制字符 %r' % ctrl
after = len(t.encode('utf-8'))
assert after <= 65230, '超预算: %d B（before %d）' % (after, before)
io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
print('AGENTS.md before %d after %d delta %+d crlf 0 ctrl 0 headroom %d' % (before, after, after - before, 65244 - after))
