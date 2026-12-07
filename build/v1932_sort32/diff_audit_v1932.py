# -*- coding: utf-8 -*-
"""v1932 差异审计：证明"除手臂段与派发 3 行外，本包 kernel 与父包逐字节相同"。

为什么需要它：三套冻结门禁（`_suite_vec/_suite_cells/_suite_seg`）的 TU **故意不给
`RADIUS_HAVE_VEC`**，所以它们连父包的向量臂都不编译，更不可能编译本臂（本臂用到
`Sort32/MrgSort/MrgSortSrcList/MrgSort4Info/int↔float/int64←int32 Cast`，这些原语只在
真机头文件与仓库自带 sim shim 里存在）。⇒ 它们对本包的唯一可检验断言是
"没碰过的东西逐字节没变"。本脚本把这条断言变成机器可核对的读数。
"""
import io, hashlib, sys, difflib

PAR = 'ops/radius/v1923-dma-tiling/op_kernel/radius.cpp'
OUR = 'ops/radius/v1932-c6-sort32/op_kernel/radius.cpp'


def rd(p):
    b = open(p, 'rb').read()
    return b, b.decode('utf-8')


bp, tp = rd(PAR)
bo, to = rd(OUR)
print('parent: %s  %d B  %d 行  crlf=%d  md5=%s'
      % (PAR, len(bp), tp.count('\n'), bp.count(b'\r\n'), hashlib.md5(bp).hexdigest()))
print('ours  : %s  %d B  %d 行  crlf=%d  md5=%s'
      % (OUR, len(bo), to.count('\n'), bo.count(b'\r\n'), hashlib.md5(bo).hexdigest()))

sp = tp.split('\n')
so = to.split('\n')
sm = difflib.SequenceMatcher(None, sp, so, autojunk=False)
ops = [o for o in sm.get_opcodes() if o[0] != 'equal']
print('\n差异块（%d 个）：' % len(ops))
tot_ins = tot_del = 0
for tag, i1, i2, j1, j2 in ops:
    tot_ins += (j2 - j1)
    tot_del += (i2 - i1)
    head = so[j1][:96] if j1 < len(so) else ''
    tail = so[j2 - 1][:96] if j2 > j1 and j2 - 1 < len(so) else ''
    print('  %-8s parent L%d..%d (%d) → ours L%d..%d (%d)' % (tag, i1 + 1, i2, i2 - i1, j1 + 1, j2, j2 - j1))
    print('      + %s' % head)
    if j2 - j1 > 1:
        print('      … %s' % tail)

print('\n新增行合计 %d，删除行合计 %d' % (tot_ins, tot_del))

# ---- 结构性判定：每个差异块必须落在"手臂段"或"派发 3 行"里 ----
arm_lo = next(k for k, l in enumerate(so) if l.startswith('#if RADIUS_V1932')) + 1
arm_hi = next(k for k, l in enumerate(so) if l.startswith('#endif  // RADIUS_V1932')) + 1
disp = [k + 1 for k, l in enumerate(so) if 'RadiusGrid2DSort32<DD, FP16>' in l and 'if (' in l]
print('\n手臂段（第一段 #if RADIUS_V1932 … #endif）：ours L%d..L%d' % (arm_lo, arm_hi))
print('派发调用行：ours %s' % disp)

bad = []
for tag, i1, i2, j1, j2 in ops:
    # 手臂段含它前面的 `#ifndef RADIUS_V1932 / #if defined(V1932_OFF)` 开关头（同一次 splice 写入）
    inside_arm = (j1 + 1) >= arm_lo - 12 and j2 <= arm_hi + 4
    near_disp = any(abs(j1 + 1 - d) <= 6 or abs(j2 - d) <= 6 for d in disp)
    if not (inside_arm or near_disp):
        bad.append((tag, i1 + 1, i2, j1 + 1, j2))

print('')
if bad:
    print('RESULT: DIFF OUT OF SCOPE  %s' % bad)
    sys.exit(1)
print('RESULT: DIFF SCOPE OK（全部差异 = 手臂段 + 派发块；其余逐字节同父包）')

# ---- 复原检验：把手臂段与派发块从 ours 删掉，应当 == parent ----
drop = set()
for tag, i1, i2, j1, j2 in ops:
    for k in range(j1, j2):
        drop.add(k)
restore = [l for k, l in enumerate(so) if k not in drop]
print('复原后行数 %d，父包行数 %d' % (len(restore), len(sp)))
if restore == sp:
    print('RESULT: RESTORE OK（删掉新增行后与父包逐行相同 ⇒ 冻结门禁的"旧路自比旧路"结论可直接继承）')
else:
    d = [k for k in range(min(len(restore), len(sp))) if restore[k] != sp[k]]
    print('RESULT: RESTORE MISMATCH 首个不同行 %s' % (d[:3],))
