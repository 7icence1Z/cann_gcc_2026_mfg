# -*- coding: utf-8 -*-
# [v2035] 一次性把 `RadiusSmallDirect` 里 3 段历史设计注释压成短版，纯注释、零代码改动。
#   目的：4 个上传文件总量必须 < 385 000 B（父包已用 382 353 B）。被删的论证搬进本包 NOTES.md §5。
import sys

P = 'ops/radius/v2035-us4-body/op_kernel/radius.cpp'

NEW_A = [
    '    // 4. 正序逐查询：唯一一次 GatherMask 压实 + 浮点魔数链造两份输出（零 V→S、零溢写）',
    '    //   [v1998/v2006] 查询铺 lane：`rem = min(Tb, nq-q0)` 条查询拼成 `rem*as` lane ⇒ `Mul`/`Add`/',
    '    //   `CompareScalar` 从「每查询一组」降到「整批一组」。不变量：距离只在各自 `as` 段的前 `al` lane',
    '    //   上算、掩码段边界 `t*as` 是 32 的倍数 ⇒ 与逐查询逐位同判（差别只是分几次发射）。',
]
NEW_B = [
    '    //   [v1930] 压实落「大缓冲 + 定长拷贝」：容量 >= nvu ⇒ 永不越界；预先 Duplicate 成 -1 ⇒ 尾部天然',
    '    //   -1、不需要知道命中数 ⇒ 0 次 V→S 标量读、0 次逐槽 SetValue、0 次 PIPE_ALL。',
]
NEW_C = [
    '    //   [v1952] 收尾 = 1 次 `GatherMask(tmpf <- ixf)`（`ixf` 是 float 恒等表：省掉 `qq` 递推与 int→float',
    '    //   `Cast`）+ `Cast(o1i <- tmpf, CAST_ROUND, kk8)` + o0 行 32-lane 浮点魔数链',
    '    //   `Mins→Adds→Mul→Adds→Cast`（真机 8/8 先例 `v1942-cells-novs`；`Mul` 在 float 域，不碰 §0.5 的',
    '    //   int32 `Muls` 造表那条坑）。',
]
# (1-based inclusive range, replacement)
PLAN = [(3212, 3234, NEW_C), (3200, 3210, NEW_B), (3184, 3198, NEW_A)]

b = open(P, 'rb').read()
assert b.count(b'\r\n') == 0, 'CRLF found'
lines = b.split(b'\n')

def txt(n):
    return lines[n - 1].decode('utf-8')

if '--apply' not in sys.argv:
    for a, z, _ in PLAN:
        print('--- %d: %s' % (a, txt(a)))
        print('--- %d: %s' % (z, txt(z)))
        print('--- %d: %s' % (a - 1, txt(a - 1)))
        print('--- %d: %s' % (z + 1, txt(z + 1)))
    sys.exit(0)

for a, z, rep in PLAN:      # 已按行号从大到小排序，替换不影响更前面的行号
    for i in range(a, z + 1):
        assert lines[i - 1].startswith(b'    //'), 'not a comment line: %d' % i
    lines[a - 1:z] = [s.encode('utf-8') for s in rep]

open(P, 'wb').write(b'\n'.join(lines))
print('done')
