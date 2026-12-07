# -*- coding: utf-8 -*-
"""把两处 `MTE2_S` 事件对换成 `PipeBarrier<PIPE_ALL>()`。

为什么必须换（不是风格问题）：
  常设门禁 `_suite_vec/_suite_cells/_suite_seg/v1032_pc` 都拿**冻结的**本地桩
  （`build/research/2dtile/shim2dt.h`）编包体的 B 列，而桩的 `enum class HardEvent` 只有 9 个枚举、
  **没有 `MTE2_S`** ⇒ 包体里出现这个名字，五道门**全部编译失败**（实测：3 道门 + v1032_pc 全红）。
  门禁在冻结区，不许改；`-DMTE2_S=MTE2_V` 只能在**本包自带的** test_v1972.py 里生效。
  ⇒ 改用 `PipeBarrier<PIPE_ALL>()`：桩支持、真机支持、语义**严格更强**（全 pipe 互斥 ⊇ MTE2→S），
  且这正是本文件里已有的同族写法（`SetValue` 前那道 `PIPE_ALL` 就是 V→S 的等价物）。
  代价：每核多一道全屏障（≈1.04 cycle），且它等的 y DMA 本来就非等不可。
"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
P = r'build/v1972_us4/build_pkg.py'
t = io.open(P, encoding='utf-8', newline='').read()

# ---------------------------------------------------------------- (1) P-10 块
OLD10 = """# (P-10) y 预取由**标量**读 ⇒ 补一道 MTE2_S（`MTE2_V` 只覆盖向量读）
i_mv = find(dir_blk, lambda s: s.strip() == 'WaitFlag<HardEvent::MTE2_V>(0);', what='P10 MTE2_V wait')
assert dir_blk[i_mv - 1].strip() == 'SetFlag<HardEvent::MTE2_V>(0);', dir_blk[i_mv - 1]
assert dir_blk[i_mv - 2].strip().startswith('// 3. '), dir_blk[i_mv - 2]
dir_blk[i_mv - 2] = ('    // 3. 等待点数据 DMA（x 点 / y 行两笔）→ fp16 解码 → 尾部投毒 → Gather 解交错')
dir_blk[i_mv + 1:i_mv + 1] = [
    '    //   [v1972 · gap-1a] `MTE2_V` 只保证"向量能读"；y 行的取值走的是 `ybF/ybU16.GetValue`',
    '    //   = **标量读** MTE2 产物 ⇒ 必须另有一道 `MTE2_S`（同文件真机先用例：v1942 入口',
    '    //   L2674-2675 的 tiling 标量读；跨包 refs/others/code/op_kernel/pinv_compact.h:24）。',
    '    SetFlag<HardEvent::MTE2_S>(0);',
    '    WaitFlag<HardEvent::MTE2_S>(0);',
]

"""

NEW10 = """# (P-10) y 预取由**标量**读 ⇒ `MTE2_V` 不够，补一道全屏障（见文件头 _fix_pipeall 的说明）
i_mv = find(dir_blk, lambda s: s.strip() == 'WaitFlag<HardEvent::MTE2_V>(0);', what='P10 MTE2_V wait')
assert dir_blk[i_mv - 1].strip() == 'SetFlag<HardEvent::MTE2_V>(0);', dir_blk[i_mv - 1]
assert dir_blk[i_mv + 1].strip().startswith('//'), dir_blk[i_mv + 1]
dir_blk[i_mv + 1:i_mv + 1] = [
    '    //   [v1972 · gap-1a] 下面 y 行的取值走 `ybF/ybU16.GetValue` = **标量读** MTE2 产物，',
    '    //   而 `MTE2_V` 只对 V pipe 生效 ⇒ 必须再等一次。这里用 `PipeBarrier<PIPE_ALL>()`（全 pipe）',
    '    //   而不是 `SetFlag/WaitFlag<HardEvent::MTE2_S>`：两者语义后者 ⊂ 前者，但本地桩的',
    '    //   `enum class HardEvent` 里**没有** `MTE2_S`（真机有：v1942 入口 L2674-2675 逐字在用），',
    '    //   而五道常设门禁拿**冻结的**桩编本包 B 列 ⇒ 写 `MTE2_S` 会让五道门全部编译失败。',
    '    //   本文件里 V→S 也是同一个写法（串 `SetValue` 前那道 `PipeBarrier<PIPE_ALL>`）。',
    '    //   价：每核一道（≈1.04 cycle，AGENTS §0.5 第 3 条），且它等的 y DMA 本来就非等不可。',
    '    PipeBarrier<PIPE_ALL>();',
]

"""
assert t.count(OLD10) == 1, ('P-10 anchor', t.count(OLD10))
t = t.replace(OLD10, NEW10, 1)

# ---------------------------------------------------------------- (2) SEG 字面量里的同族两处
OLD_SEG = """    //   [v1972] `MTE2_V` 只保证"V 能读"；下面的 `ybU16/ybF.GetValue` 是**标量读** MTE2 产物
    //   ⇒ 必须另有一道 `MTE2_S`（同文件真机先用例：v1942 入口 L2674-2675 的 tiling 读；
    //   跨包先例 refs/others/code/op_kernel/pinv_compact.h:24）。本地桩 `HardEvent` 枚举缺
    //   这个名字 ⇒ test_v1972.py 用 `-DMTE2_S=MTE2_V` 让 token 通过（桩里两者都只是计数器）。
    SetFlag<HardEvent::MTE2_S>(0);
    WaitFlag<HardEvent::MTE2_S>(0);
"""
NEW_SEG = """    //   [v1972] `MTE2_V` 只保证"V 能读"；下面的 `ybU16/ybF.GetValue` 是**标量读** MTE2 产物
    //   ⇒ 必须再等一次。用 `PipeBarrier<PIPE_ALL>()` 而非 `MTE2_S`：语义后者 ⊂ 前者，而本地桩的
    //   `enum class HardEvent` 没有 `MTE2_S`（真机有：v1942 入口 L2674-2675 逐字在用），
    //   五道常设门禁拿冻结的桩编本包 B 列 ⇒ 写 `MTE2_S` 会让它们全部编译失败。
    PipeBarrier<PIPE_ALL>();
"""
assert t.count(OLD_SEG) == 1, ('SEG anchor', t.count(OLD_SEG))
t = t.replace(OLD_SEG, NEW_SEG, 1)

# ---------------------------------------------------------------- (3) 自检 token 表
OLD_TOK = "for tok in ('RadiusSmallDirectSeg', 'RadiusSmallEmitRow', 'MTE2_S', 'V_MTE3', 'ybU16', 'pf  = nvu'):"
NEW_TOK = "for tok in ('RadiusSmallDirectSeg', 'RadiusSmallEmitRow', 'V_MTE3', 'ybU16', 'pf  = nvu', 'PipeBarrier<PIPE_ALL>();'):"
assert t.count(OLD_TOK) == 1
t = t.replace(OLD_TOK, NEW_TOK, 1)

# ---------------------------------------------------------------- (4) 注释里提到 MTE2_S 的两处说明保留（是"为什么不用"），不动
io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
print('build_pkg.py patched: 2 sites -> PipeBarrier<PIPE_ALL>, token table updated')
print('剩余 MTE2_S 出现次数（应为 0 处**代码**，只允许注释里解释为什么不用）:',
      sum(1 for ln in t.split('\n') if 'MTE2_S' in ln))
for ln in t.split('\n'):
    if 'MTE2_S' in ln:
        print('   |', ln.strip()[:110])
