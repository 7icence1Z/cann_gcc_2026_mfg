# -*- coding: utf-8 -*-
"""把 v1350 的「读 u.plane(d)」换成「Rows 抄进 u.ys / Group 从 u.ys 读」。

原地改本包内核（不是新建第二包）。每处替换都断言唯一命中，改完打 md5 与 hunks。
备份改前内核到 build/cb01/qprefetch/_win/_v1350_pre_qys.cpp（仅供负对照与还原，不进包）。
"""
import io
import os
import shutil
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
PKG = os.path.join(ROOT, 'ops', 'radius', 'v1350-qprefetch', 'op_kernel', 'radius.cpp')
BAK = os.path.join(HERE, '_win', '_v1350_pre_qys.cpp')


def main():
    src = io.open(PKG, encoding='utf-8', newline='').read()
    assert '\r' not in src
    if not os.path.exists(BAK):
        os.makedirs(os.path.dirname(BAK), exist_ok=True)
        shutil.copyfile(PKG, BAK)
        print('备份改前内核 -> %s' % BAK)

    reps = []

    # ── 1. Rows 写侧：命中回填循环里顺手把坐标抄进 u.ys
    old = ('        for (int j=0; j<(int)count; ++j) '
           '{ u.rows.SetValue(found++, st + u.hits.GetValue(j)/(4*DD)); }')
    new = '''        for (int j=0; j<(int)count; ++j) {
            int local = (int)(u.hits.GetValue(j)/(4*DD));
            u.rows.SetValue(found, st + local);
            //   [v1350 唯一变量·写侧] 这条查询的坐标此刻就在 `u.plane(d)` 的 `local` 槽
            //   （同一 slab、同一循环、同一时刻）⇒ 直接抄进 `u.ys` 的第 `found` 组。
            //   `u.ys` 是 [DD][512] 平面、Rows/Group 之间无人写它（见包内 NOTES §2 区间表）
            //   ⇒ 门只按容量卡：`found < 512`。超了就整格退回 GM（读侧同一道门）。
            if (found < 512) {
                for (int d=0; d<DD; ++d) { u.ys.SetValue(d*512+found, u.plane(d).GetValue(local)); }
            }
            ++found;
        }'''
    reps.append(('rows-write', old, new))

    # ── 2. 门：按本格命中查询数 size，不按 length / first / a.m
    reps.append(('gate', 'const bool ubQuery = (celLen <= u.slab) && (first == 0);',
                 'const bool ubQ = (celSize <= 512);'))

    # ── 3. 读侧：从 u.ys 读，GM 只留在 else
    old = '''        int slot = u.rows.GetValue(first+q);
        if (ubQuery) {
            for (int d=0; d<DD; ++d) { p[d] = u.plane(d).GetValue(slot); }
        } else {
            RadiusLoadPoint<DD,FP16>(a.y,epoch+slot,p[0],p[1],p[2]);
        }'''
    new = '''        if (ubQ) {
            for (int d=0; d<DD; ++d) { p[d] = u.ys.GetValue(d*512+first+q); }
        } else {
            RadiusLoadPoint<DD,FP16>(a.y,epoch+u.rows.GetValue(first+q),p[0],p[1],p[2]);
        }'''
    reps.append(('read', old, new))

    # ── 4. 快路下不再回写 u.ys（同值写）；回退路必须继续写，Exact 靠它
    reps.append(('ys-writeback', '            u.ys.SetValue(d*512+q,p[d]);',
                 '            if (!ubQ) { u.ys.SetValue(d*512+q,p[d]); }'))

    # ── 5. 入参改名（原来叫 celLen，只给旧门用）
    reps.append(('param', 'int first, int nq, int celLen) {',
                 'int first, int nq, int celSize) {'))

    # ── 6. 调用点：传本格命中查询数 size
    reps.append(('callsite',
                 'RadiusCellGroup<DD,FP16>(a,u,epoch,first,size-first<512 ? size-first : 512,length);',
                 'RadiusCellGroup<DD,FP16>(a,u,epoch,first,size-first<512 ? size-first : 512,size);'))

    for name, old, new in reps:
        assert src.count(old) == 1, '命中数 %d ≠ 1：%s' % (src.count(old), name)
        src = src.replace(old, new, 1)
        print('  ✓ %-12s 替换 1 处' % name)

    # ── 7. 旧注释块整段换掉（含 ⇒/⚠️ 等非 ASCII，按行范围替换）
    L = src.split('\n')
    i = next(k for k, l in enumerate(L) if '查询坐标的来源' in l)
    j = next(k for k, l in enumerate(L) if 'const bool ubQ = (celSize <= 512);' in l)
    assert j - i >= 10, (i, j)
    assert L[i].lstrip().startswith('//') and L[j - 1].lstrip().startswith('//')
    cmt = '''    // ===== [v1350 · 本包唯一变量] 查询坐标的来源：GM 逐行重读 → `u.ys` 的命中槽位
    //   写侧在 `RadiusCellRows` L1521 那个回填循环里：它本来就算出了这条查询在 `u.plane(d)`
    //   里的槽号 `local`（`u.rows[found] = st + local`），顺手再抄 DD 个数进 `u.ys[d*512+found]`。
    //   读侧就是这里：直接取 `u.ys[d*512+first+q]`，不再回 GM 跑 `RadiusLoadPoint`。
    //   取一次坐标的价：DD×280 cycle（GM 标量读）→ DD×8.5（UB 标量读）。
    //   ⚠️ 门只许挂在 `celSize`（本格命中查询数）上 —— `u.ys` 的维度就是 512：
    //     · 写侧 `found < 512`、读侧 `celSize <= 512`，两处同一个数，同一道门；
    //     · `celSize > 512` ⇒ 整格回退 GM（写侧根本没写满，读侧若只回退后半段会读到上一格残留）；
    //     · 与 `length`/`first`/`a.m` 都无关：Rows 跨 slab 用**全局** `found` 递增，Group 用
    //       `first+q` 递增，二者逐位同构（size ≤ 512 时 `first` 恒 0、`nq == size`）。
'''.split('\n')
    L[i:j] = cmt[:-1]
    src = '\n'.join(L)

    io.open(PKG, 'w', encoding='utf-8', newline='\n').write(src)
    import hashlib
    b = io.open(PKG, 'rb').read()
    print('\n新内核 %d B  md5=%s  行数=%d' % (len(b), hashlib.md5(b).hexdigest().upper(),
                                            src.count('\n')))
    print('CRLF=%d  残留 ubQuery=%d  u.plane(d).GetValue(slot)=%d'
          % (src.count('\r'), src.count('ubQuery'), src.count('u.plane(d).GetValue(slot)')))


main()
