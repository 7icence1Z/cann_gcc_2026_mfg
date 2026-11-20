# -*- coding: utf-8 -*-
"""r4_03 第 2 轮：加差分对照臂。
mode 20 = dst 运行期偏移（pref[t8]），dump 到 o0[0..2056]
mode 22 = dst 编译期常量槽（t8*256），dump 到 o0[2100..4156]  ← 与 20 预期逐位相同
mode 21 保留代码但不再跑（它已经判出 507035 对齐墙）。
"""
import io

p = r'build\devlab\research\c4\r4_03_packprobe.sh'
s = io.open(p, encoding='utf-8', newline='').read()
miss = []


def rep(old, new, tag):
    global s
    if old in s:
        s = s.replace(old, new, 1)
    else:
        miss.append(tag)


# 1) 分支与偏移：加 mode 22
rep("""        if (mode == 20u || mode == 21u) {""",
    """        if (mode == 20u || mode == 21u || mode == 22u) {""", 'branch')

rep("""            const int32_t  dsh = (mode == 21u) ? 1 : 0;""",
    """            const int32_t  dsh = (mode == 21u) ? 1 : 0;
            // mode 22 = 编译期常量槽（lead 的退路分支）：dst 恒为 t8*256，不用任何运行期偏移
            const int32_t  o21 = (mode == 22u) ? 2100 : 0;""", 'dsh')

rep("""                    GatherMask(pk[(int32_t)(pref[t8] + (uint32_t)dsh)], ixs,""",
    """                    const uint32_t dof = (mode == 22u) ? (t8 * 256u)
                                                       : (pref[t8] + (uint32_t)dsh);
                    GatherMask(pk[(int32_t)dof], ixs,""", 'dof')

# 2) dump 基址按臂分开
rep("""                if (nbase == 0 && qb == 0u) {
                    for (int32_t s = 0; s < 2048; ++s) {
                        p0[s] = (int64_t)pk.GetValue(s);
                    }
                    for (int32_t u = 0; u < 9; ++u) { p0[2048 + u] = (int64_t)pref[u]; }
                }""",
    """                if (nbase == 0 && qb == 0u) {
                    for (int32_t s = 0; s < 2048; ++s) {
                        p0[o21 + s] = (int64_t)pk.GetValue(s);
                    }
                    for (int32_t u = 0; u < 9; ++u) { p0[o21 + 2048 + u] = (int64_t)pref[u]; }
                }""", 'dumpbase')

# 3) driver：只跑 0 / 20 / 22，验证基址随臂走
rep("""        const int MODES[3] = {0, 20, 21};""",
    """        const int MODES[3] = {0, 20, 22};""", 'modes')

rep("""            if (mode == 20 || mode == 21) {""",
    """            if (mode == 20 || mode == 22) {""", 'verify')

rep("""                const int sh = (mode == 21) ? 1 : 0;""",
    """                const int sh = 0;                       // 两臂都无 4 B 位移
                const int bs = (mode == 22) ? 2100 : 0;  // 该臂的 dump 基址""", 'sh')

# 4) 判据改用 got0[bs + ...]
for old, new in (
    ('if (got0[(size_t)(sl2 + sh)] != exp) {', 'if (got0[(size_t)(bs + sl2 + sh)] != exp) {'),
    ('if (got0[(size_t)(2048 + u + sh)] != 256 * u) { ++bade; }',
     'if (got0[(size_t)(bs + 2048 + u + sh)] != 256 * u) { ++bade; }'),
    ('(firstbad < 0) ? 0LL : (long long)got0[(size_t)(firstbad + sh)],',
     '(firstbad < 0) ? 0LL : (long long)got0[(size_t)(bs + firstbad + sh)],'),
):
    rep(old, new, 'chk:' + old[:30])

io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('miss:', miss)
bad = [c for c in s if ord(c) < 0x20 and c not in '\n\t']
print('control:', bad, 'bytes:', len(s.encode('utf-8')))
