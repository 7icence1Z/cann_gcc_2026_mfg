# -*- coding: utf-8 -*-
# [v2035] 第二刀：再压 2 段历史注释（纯注释、零代码改动），为体积闸留出余量。
#   注意 `const int32_t Tb = ...` 夹在两段注释中间（3229），必须分开替换。
P = 'ops/radius/v2035-us4-body/op_kernel/radius.cpp'

NEW_A = [
    '    //   [v1998] `oIX` 零新增 UB 复用成两块 float 栈（`tot8 <= 1024` ⇒ 各声明 1024）：`cS` 压实结果行',
    '    //   栈（魔数链输入）、`qv` 行常量 `qi+1`（魔数链乘数）。`GatherMask` 写出长度是 `selv`（可到 `nvu`）',
    '    //   ⇒ 压实先落 `tmpf`(NBB)，再用 1 条 `Adds(行, tmpf, 0.0f, kk8)` 把前 `kk8` 个发布进栈。',
]
NEW_B1 = [
    '    //   [v2006] 批量宽度 `Tb = min(4, NBB/as)`：一批要住 `Tb*as` 个 float（`d2`/`tt` 各 16 KB）与',
    '    //   `Tb*as` 个掩码 bit（`oMK` 512 B）⇒ `Tb*as <= 4096` 是**容量**（不是"某条 op 最多几条"）；',
    '    //   步长 `as = ceil256(al) >= 64` ⇒ `Tb >= 2`，批量分支永远取得满 2 条以上。',
]
NEW_B2 = [
    '    //   整批 `CompareScalar` 的前提只剩 `rem >= 2`（`as % 256 == 0` 恒成立；`ignSame` 改成整批一次',
    '    //   毒化 `d2[t*as+qi]`，同一 lane 同一毒值 ⇒ 与逐查询毒化逐位同）。',
    '    //   [v2027] 段循环只剩「整段一圈」⇒ 恒 `qseg == nq`。',
]
PLAN = [(3230, 3237, NEW_B2), (3222, 3228, NEW_B1), (3208, 3217, NEW_A)]

b = open(P, 'rb').read()
assert b.count(b'\r\n') == 0
lines = b.split(b'\n')
for a, z, rep in PLAN:
    for i in range(a, z + 1):
        assert lines[i - 1].startswith(b'    //'), 'not a comment: %d' % i
    print('%d| %s' % (a, lines[a - 1].decode('utf-8')))
    print('%d| %s' % (z, lines[z - 1].decode('utf-8')))
    print('%d| %s' % (z + 1, lines[z].decode('utf-8')))
    lines[a - 1:z] = [s.encode('utf-8') for s in rep]

open(P, 'wb').write(b'\n'.join(lines))
print('done')
