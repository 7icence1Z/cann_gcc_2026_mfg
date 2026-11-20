# -*- coding: utf-8 -*-
"""第 150 炮生成器：`v350-noprobe1` = `v342` 网格臂内**所有"无真机背书"的用法一次性退回已证形态**。

背景（第 148 炮真机）：`v342`（NB=2048、`Gather` 偏移 24564 B、UB 92480 B，与 8/8 的 `v332` 逐位同包线）
用例 3 仍 `ACL error 507035`（vector core exception）⇒ **块宽/偏移/UB 三件事无罪**。
剩下与 8/8 真机形态不一致的用法只有五处，本包全部处理掉：

  A. 「探针 1」整块（进函数无条件跑，含 2 次 `GatherMask`/`CompareScalar`/`GetValue` 读写序）⇒ **删**。
  B. `LocalTensor<uint32_t> mk32` 独立句柄当掩码（无背书）⇒ **删句柄**，改 `mk8.ReinterpretCast<uint32_t>()`
     （= v344 L1373 真机 8/8 的写法）。
  C. `if (a.ignSame) { … mk32.SetValue(w, mw & ~(1u << bit)) }` —— 标量改掩码位、依赖**掩码 32 位字内位序**
     （LSB-first 还是 MSB-first 从未测出来，探针正是为测它而发、结果崩了）⇒ **删**。
  D. 自剔除改为**取出时逐槽跳过**（`g == qbase+q ⇒ continue`），与 `v332` 标量内层逐位同口径，不碰掩码。
  E. 截断口径随之改成 `t < selCnt && cntq < kk`（旧写法先算 `take = min(selCnt, room)` 再写）。

⇒ 本包之后，网格臂里**唯一**还没有真机背书的调用只剩一个：`GatherMask` 的 `dst ≠ src0` 形态（C 段落删除）。
第 151 炮 = 若仍崩，把这一处也改成 in-place（`v344` 同形），见 `build/_mk_v351.py`。
"""
import io, os, shutil, sys, hashlib
sys.stdout.reconfigure(encoding='utf-8')

ROOT = r'D:\cann_gcc_2026_mfg'
SRC = os.path.join(ROOT, 'ops', 'radius', 'v342-densenb2048')
DST = os.path.join(ROOT, 'ops', 'radius', 'v350-noprobe1')
KERN = 'op_kernel/radius.cpp'
SRC_MD5 = '1363AE39275341E5884362D0FC10EC4F'

src_k = os.path.join(SRC, KERN)
got = hashlib.md5(open(src_k, 'rb').read()).hexdigest().upper()
assert got == SRC_MD5, 'v342 kernel md5 %s != %s（源包被动过）' % (got, SRC_MD5)

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
print('copytree ok ->', DST)

p = os.path.join(DST, KERN)
t = io.open(p, encoding='utf-8', newline='').read()
assert '\r' not in t
assert not [c for c in t if ord(c) < 0x20 and c not in '\n\t']
lines = t.split('\n')

# ================= A) 摘掉「探针 1」整块 =================
i0 = None
for i, l in enumerate(lines):
    if '探针 1：掩码位序' in l:
        assert i0 is None, '探针注释出现多次'
        i0 = i
assert i0 is not None, '未找到探针 1 注释'
i1 = None
for i in range(i0, i0 + 80):
    if 'if (pc != 0u) { return false; }' in lines[i]:
        i1 = i
        break
assert i1 is not None, '未找到 pc!=0 断言行'
i2 = i1 + 1
assert lines[i2].strip() == '}', 'pc 断言后不是块收尾: %r' % lines[i2]
print('A) probe1 block  L%d..L%d  (%d 行)' % (i0 + 1, i2 + 1, i2 - i0 + 1))

blk = '\n'.join(lines[i0:i2 + 1])
for pat, n in (('GatherMask(', 2), ('CreateVecIndex(', 2), ('CompareScalar(', 2),
               ('GetValue(', 6), ('gLsb', 3)):
    got = blk.count(pat)
    assert got == n, '块内 %s 计数 %d != 预期 %d' % (pat, got, n)
assert 'return true' not in blk

NEW = [
    '    // [v350 · 第 150 炮 A] **摘掉「探针 1」整块**：它在进函数时无条件执行，且是全文件唯一',
    '    //   拿 `GatherMask` 做"数数"试验的地方（两次、固定 64/32 长度）。探针要测的"掩码字内位序"',
    '    //   现在用不着了 —— 自剔除改成取出时逐槽跳过（D 段），完全不碰掩码。',
]
lines[i0:i2 + 1] = NEW
out = '\n'.join(lines)

# ================= B) 删掉独立 mk32 句柄，改用 ReinterpretCast =================
OLD_B = '    LocalTensor<uint32_t> mk32(TPosition::VECCALC, oMK,  LV_MK / 4u);\n'
assert out.count(OLD_B) == 1, 'B) mk32 声明锚点命中 %d 次' % out.count(OLD_B)
out = out.replace(OLD_B, '')

# ================= C) 删掉"标量清掩码位"那一段（依赖未测出的位序） =================
OLD_C = """                // ignore_same_index：全局号 j == i 必须剔除（本块内就是第 (i - nbase) 位）
                if (a.ignSame) {
                    const int64_t lx = (qbase + q) - nbase;
                    if (lx >= 0 && lx < valid) {
                        SetFlag<HardEvent::V_S>(0);
                        WaitFlag<HardEvent::V_S>(0);
                        const uint32_t w = (uint32_t)(lx >> 5);
                        const uint32_t bit = gLsb ? (uint32_t)(lx & 31) : (uint32_t)(31 - (lx & 31));
                        const uint32_t mw = mk32.GetValue(w);
                        mk32.SetValue(w, mw & ~(1u << bit));
                        SetFlag<HardEvent::S_V>(0);
                        WaitFlag<HardEvent::S_V>(0);
                    }
                }
                PipeBarrier<PIPE_V>();"""
NEW_C = """                // [v350 · C] 原来这里要在掩码里"清掉自己那一位"，而清哪一位取决于掩码 32 位字的位序
                //   （LSB-first / MSB-first）—— 那个位序从未在真机上测出来（探针 1 就是为它而发、结果崩了）。
                //   猜错的后果不只是崩：会白丢一个有效邻居 + 多算自己 ⇒ 用例 3 会读 WA 而不是 RE，
                //   连 c4–c6 的读数一起丢掉。⇒ 整段删掉，自剔除挪到取出时逐槽跳过（D 段）。
                PipeBarrier<PIPE_V>();"""
assert out.count(OLD_C) == 1, 'C) 自剔除块锚点命中 %d 次' % out.count(OLD_C)
out = out.replace(OLD_C, NEW_C)

# ================= D) 压实：掩码改用 ReinterpretCast（v344 真机同形） =================
OLD_D = '                GatherMask(sel, ixs, mk32, true, nvu, {1, 1, 0, 0}, selCnt);'
NEW_D = ('                // [v350 · D] 掩码改用 `mk8.ReinterpretCast<uint32_t>()`，与第 145 炮 v344 L1373 真机 8/8 同形\n'
         '                GatherMask(sel, ixs, mk8.ReinterpretCast<uint32_t>(), true, nvu, {1, 1, 0, 0}, selCnt);')
assert out.count(OLD_D) == 1, 'D) GatherMask 锚点命中 %d 次' % out.count(OLD_D)
out = out.replace(OLD_D, NEW_D)

# ================= E) 取出循环：逐槽跳过 + 直接按 kk 截断 =================
OLD_E = """                int64_t cntq = (int64_t)qct.GetValue((uint32_t)q);
                int64_t take = (int64_t)selCnt;
                const int64_t room = kk - cntq;
                if (take > room) { take = room; }           // cnt > K ⇒ 截断（v332 同口径）
                for (int64_t t = 0; t < take; ++t) {
                    const int64_t v = (int64_t)sel.GetValue((uint32_t)t);
                    const int64_t g = nbase + v;   // sel 直接是块内下标 e（不再除 DD*4，无双换算）
                    RadiusPut(a.o0, a.o1, (qbase + q) * kk + cntq, qbase + q, g, a0, b0, a1, b1);
                    ++cntq;
                }"""
NEW_E = """                int64_t cntq = (int64_t)qct.GetValue((uint32_t)q);
                // [v350 · E] ignore_same_index = **取出时逐槽跳过**（与 v332 标量内层逐位同口径）；
                //   截断口径同 v332：`cntq` 到 `kk` 就停（不再先算 take/room）。
                for (int64_t t = 0; t < (int64_t)selCnt && cntq < kk; ++t) {
                    const int64_t v = (int64_t)sel.GetValue((uint32_t)t);
                    const int64_t g = nbase + v;   // sel 直接是块内下标 e（不再除 DD*4，无双换算）
                    if (a.ignSame && g == qbase + q) { continue; }
                    RadiusPut(a.o0, a.o1, (qbase + q) * kk + cntq, qbase + q, g, a0, b0, a1, b1);
                    ++cntq;
                }"""
assert out.count(OLD_E) == 1, 'E) 取出循环锚点命中 %d 次' % out.count(OLD_E)
out = out.replace(OLD_E, NEW_E)

# ================= 反向自检 =================
for pat in ('探针 1：掩码位序', 'CompareScalar(mk8, d2, 0.5f', 'sel.GetValue(0u) != 0u',
            'if (pc != 0u)', 'gLsb', '0xC0000000u', 'mk32', 'int64_t take', 'const int64_t room'):
    assert pat not in out, '残留: %s' % pat
assert out.count('if (a.ignSame && g == qbase + q) { continue; }') == 1, '取出时的自剔除跳过没写进去'
assert out.count('GatherMask(') == 1, 'GatherMask 剩 %d（应只剩每查询那 1 处）' % out.count('GatherMask(')
assert out.count('CompareScalar(') == 1, 'CompareScalar 剩 %d' % out.count('CompareScalar(')
assert out.count('CreateVecIndex(') == 1, 'CreateVecIndex 剩 %d（应只剩恒等表那 1 处）' % out.count('CreateVecIndex(')
assert 'ReinterpretCast<uint32_t>()' in out
assert '\r' not in out
assert not [c for c in out if ord(c) < 0x20 and c not in '\n\t']

io.open(p, 'w', encoding='utf-8', newline='\n').write(out)
b = out.encode('utf-8')
MD5 = hashlib.md5(b).hexdigest().upper()
print('kernel  %d B  md5 %s  lines %d  crlf 0' % (len(b), MD5, out.count('\n') + 1))
print('UB 与 v342 逐位相同（未动任何槽、未新增缓冲）: DD=2 74176 B  DD=3 92480 B')
print('Gather 偏移上限  DD=2 %d B  DD=3 %d B' % (2047 * 2 * 4, 2047 * 3 * 4))

# ================= NOTES.md =================
NOTES = """# v350-noprobe1 —— 第 150 炮：网格臂里"无真机背书"的用法一次性退回已证形态

## 1 为什么发这一发（它回答什么）

第 148 炮 `v342-densenb2048`（sid `6aff692885ad43bbe03a743d`，05:24:56）：
`c1 Pass 48.240 µs`、`c2 Pass 19.433 µs`、**`c3 Runtime Error`**（判题原文 `[Execution failed] returncode=2` / `ACL error 507035`）、`c4–c8 Skipped`。

那一发的块宽**已经**是 2048（= `v332` 第 140/144 炮真机 8/8 跑过的宽度）：`Gather` 字节偏移上限 **16376 / 24564 B**、
UB 峰值 **74176 / 92480 B**、`UNIT` 与两张索引表形态全部与 `v332` 同包线。**它仍崩** ⇒ 第 147 炮的归因（"块宽太大"）**被真机否掉**。

于是逐行对比"8/8 跑过的形态"与 `v342`，网格臂（`RadiusGridScan`）里**没有真机背书**的用法只剩下面五处，本包**全部**处理：

| # | `v342` 的写法 | 问题 | 本包改成 |
|---|---|---|---|
| A | 「探针 1」整块（`L1000–L1045`，46 行） | 进函数**无条件**执行；两次 `GatherMask` 当"数数"试验；`CompareScalar` 后立刻标量 `GetValue` | **删除**（位序猜测改用 D 段绕开） |
| B | `LocalTensor<uint32_t> mk32(TPosition::VECCALC, oMK, LV_MK/4u)` 当掩码句柄 | 独立句柄无背书（`v344` 用同一对象转型） | **删句柄**，改 `mk8.ReinterpretCast<uint32_t>()` |
| C | `if (a.ignSame) { … mk32.SetValue(w, mw & ~(1u << bit)) }` | 清哪一位依赖**掩码 32 位字内位序**（LSB/MSB 从未测出）；猜错 ⇒ 白丢一个有效邻居、多算自己 ⇒ 读 **WA**（把 c4–c6 读数一起丢掉） | **整段删除** |
| D | 自剔除靠改掩码 | 同上 | **取出时逐槽跳过**：`if (a.ignSame && g == qbase + q) continue;`（与 `v332` 标量内层逐位同口径） |
| E | `take = min(selCnt, kk - cntq)` 再写 `take` 个 | 与 D 组合会漏槽 | 循环条件直接 `t < selCnt && cntq < kk`（`v332` 同口径） |

**⇒ 本包之后，网格臂里唯一还没有真机背书的调用只剩一个：`GatherMask` 的 `dst ≠ src0` 形态。**
（`v344` L1373 真机 8/8 跑过的是 in-place `GatherMask(ix, ix, …)`；本包仍是 `GatherMask(sel, ixs, …)`。）

## 2 预期

- **`8/8 Pass`（c3/c4/c5/c6 出读数）** ⇒ 崩因是 A/B/C 之一（最可能是 A：无条件执行 + `CompareScalar` 后立刻标量读）。
  同时**第一次拿到稠密扫的真读数**：c4 落 **450–600 µs** ⇒ 全额兑现（`t/tbest` 25.61× → ~1.0×）；9–13 ms ⇒ 跑通但没提速。
- **`c3` 仍 `Runtime Error 507035`** ⇒ A/B/C 全部无辜，病灶收窄到 **`GatherMask` 的 `dst ≠ src0`**；
  第 151 炮 = 改 in-place（`build/_mk_v351.py`：每查询 `CreateVecIndex(ixs,(int32_t)0,al)` 重建恒等表 +
  `GatherMask(ixs, ixs, mk8.ReinterpretCast<uint32_t>(), …)`，代价约 +9%）。
- **`c3` 读 `Wrong Answer`** ⇒ 已经**不崩**了（这是好消息：稠密扫跑通），只是语义还有差；
  此时 c4–c6 的读数会被判题"首败后不回传"吃掉 ⇒ 下一发仍须先修语义，同时把 c3 的 `precision` 抄进台账。
- `c1/c2` 应与第 144/148 炮同量级（**46–50 µs / 13–20 µs**）；它们不进网格臂，对它们是构造性 no-op。
- `TLE` ⇒ 稠密扫跑通了但极慢（每轮点重读 `⌈m_c/QM⌉` 次）⇒ 转调 `GRID_QMAX` 轮数，别再动块宽。

## 3 读法

1. **首看 c3 的三态**：`Pass` / `Wrong Answer` / `Runtime Error`。前两者都证明"A/B/C 不是崩溃源"。
2. 只要 c3 不崩，**逐格记 µs**并算 `t/tbest`，与第 144 炮（`2042.967 / 12646.850 / 10340.127 / 9675.800`）
   **逐格**比，**不许只报均分**：c3/c4/c5/c6 四格全部要给绝对变化。
3. c4 与 **ALU 地板 450 µs**、c5 与 **197 µs** 比；c6 无独立地板，按 c4 同比例外推。
4. 判题原文无论 `507035` 还是别的码，**必须原文抄进台账**（`ACL error xxx` 才能判断是不是同一种崩溃）。

## 4 与 `v342` 的逐字差异（本包 = 五处，全部是"删/改用已证写法"）

- `op_kernel/radius.cpp`：A 段 `L1000–L1045`（46 行）⇒ 3 行注释；B 段删 1 行（`mk32` 声明）；C 段 16 行 ⇒ 4 行注释；
  D 段 1 行改写；E 段 11 行 ⇒ 12 行。
- **其余逐字节相同**：`NB = 2048`、`UNIT`、UB 布局（未新增/未移动任何槽）、`ixs`/`ix` 两张表、dispatch、host、两个 tiling 头。
- 自检（生成时断言通过）：块内 `GatherMask×2 / CreateVecIndex×2 / CompareScalar×2 / GetValue×6 / gLsb×3`；
  替换后全文件 `GatherMask×1`、`CompareScalar×1`、`CreateVecIndex×1`、`a.ignSame×1`，
  `gLsb` / `mk32` / `int64_t take` / `const int64_t room` / `探针 1` / `0xC0000000u` / `if (pc != 0u)` **零残留**。
"""
nb = os.path.join(DST, 'NOTES.md')
io.open(nb, 'w', encoding='utf-8', newline='\n').write(NOTES)
print('NOTES  %d B' % len(NOTES.encode('utf-8')))
print('MD5=%s' % MD5)
