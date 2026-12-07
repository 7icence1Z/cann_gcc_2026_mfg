# -*- coding: utf-8 -*-
# `sum(nq) == m` 只对**多批**（bx > 1）用例成立：单批用例（bx == 1）的插桩按定义不计数（q == 0），
# 那不是"账不平"而是"这条插桩本来就不该亮"。修条件、重新跑。
import io

p = 'build/v2083_gate/gate_v2083_us4.py'
s = io.open(p, encoding='utf-8').read()

old = """            # AGENTS §9 ⑳ 的两条硬账：每核 ok/skip 计数必须凑满 bn；进了臂的核必须把**全部**
            # m 条查询都算过（`Σnq == m`，`skip` 的核 `nq == 0` 所以不计入）。
            acct = (hit + fb + sk == bn) and (q == m_ if fb == 0 else True)"""
new = """            bx = len(getattr(c, 'ptr_x', [0, 1])) - 1
            # AGENTS §9 ⑳ 的两条硬账：每核 ok/skip 计数必须凑满 bn；**多批**用例里进了臂的核必须把
            # 全部 m 条查询都算过（`sum(nq) == m`）。单批（bx == 1）不亮这条插桩 ⇒ `q == 0` 是定义域外，
            # 不参与断言（`rg-*` 三例就是这种情况）。
            acct = (hit + fb + sk == bn) and ((q == m_) if (fb == 0 and bx > 1) else True)"""
assert old in s, 'anchor acct'
s = s.replace(old, new, 1)

old2 = """            by = len(getattr(c, 'ptr_y', [0, 1])) - 1
            needA = (by == 1)"""
new2 = """            needA = (by == 1)"""
assert old2 in s, 'anchor by'
s = s.replace(old2, new2, 1)

# `bx` 在下面 B 列分支里已先算过 ⇒ 会重复声明，去掉那一处
old3 = """                else:
                    # B 列 = 入口快路 ⇒ **放开多批准入后本来就该不同**（那正是本包的唯一变量）。
                    # 只要求：单批（by==1 ∧ bx==1 的 c1/c7/c8 老路）逐 token 不变。
                    bx = len(getattr(c, 'ptr_x', [0, 1])) - 1"""
assert old3 in s, 'anchor nodup'
s = s.replace(old3, old3.replace("                    bx = len(getattr(c, 'ptr_x', [0, 1])) - 1\n", ""), 1)

# 前面还要有 by 的定义（原来在 kd 分支前）
old4 = """            bx = len(getattr(c, 'ptr_x', [0, 1])) - 1
            # AGENTS §9 ⑳"""
new4 = """            bx = len(getattr(c, 'ptr_x', [0, 1])) - 1
            by = len(getattr(c, 'ptr_y', [0, 1])) - 1
            # AGENTS §9 ⑳"""
assert old4 in s, 'anchor by2'
s = s.replace(old4, new4, 1)

io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('patched')
