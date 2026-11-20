# -*- coding: utf-8 -*-
"""复核 data/STATEMENT_MAP.md 第 1 节：每条原文串必须**恰好**出现在它声称的 raw-LF 行上。

用法：python build/_lead_stmtmap_check.py      # 任一条对不上 ⇒ 非零退出

⚠️ 2026-11-18 00:2x 重写原因：`data/statements.md` 是 `\r\r\n` 换行，用 `io.open(...).read()`
（Python 默认 universal-newline）数行会比 `grep`/`read` 多出 228~295 行，整套行号会集体漂移。
本脚本现在用 `newline=''` 读（不做换行翻译），所以输出的行号与 `grep -n` 逐字一致。
"""
import sys

STMT = 'data/statements.md'

# (raw-LF 行号, 必须在该行出现的子串)
CLAUSES = [
    (242, '## 04 点云计算：Radius'),
    (252, '对每个查询点 y[i]（按 i 升序）'),
    (253, '按 j = x 批内起始序号升序扫描'),
    (253, 'float32 计算'),
    (254, '若 d2 <= r*r'),
    (254, '剔除条件 = x 的全局序号等于查询全局序号 i'),
    (255, '收满 max_num_neighbors 个后停止'),
    (255, '不是按距离取最近 K'),
    (256, '[i·max_num_neighbors, (i+1)·max_num_neighbors)'),
    (257, 'out[0, s] = 查询索引 i，out[1, s] = 参考索引 j；未命中槽位填充 (-1, -1)'),
    (258, '每查询命中数 ≤ max_num_neighbors'),
    (265, '| x | (N, D) | float32/float16 |'),
    (266, '| y | (M, D) | float32/float16 |'),
    (267, '| ptr_x | (Rx) | int64 |'),
    (267, '单 batch 传 [0, N]'),
    (267, 'ptr_x[Bx] = N'),
    (268, '| ptr_y | (Ry) | int64 |'),
    (268, 'ptr_y[By] = M'),
    (269, '| out | (2, E) | int64 |'),
    (271, 'r = 0 时无命中'),
    (271, '允许空 batch（ptr 相邻元素相等）'),
    (271, '批内按 x 扫描序（升序）截断'),
    (271, 'D ∈ {2, 3}'),
    (277, '| r | float | 1.0 |'),
    (278, '| max_num_neighbors | int | 32 |'),
    (279, '跳过 j == i 的索引对'),
    (291, 'radius.py'),
    (308, 'batch 边界要避免跨 batch 配对'),
    (310, '禁止跨 batch 配对'),
    (310, '禁止未命中槽位填充 (-1, -1) 以外的值（含 0）'),
]


def main():
    text = open(STMT, encoding='utf-8', newline='').read()   # ← 不做换行翻译
    lines = text.split('\n')
    bad = 0
    for ln, sub in CLAUSES:
        got = lines[ln - 1] if ln - 1 < len(lines) else '<EOF>'
        if sub in got:
            print('OK   L%-4d %s' % (ln, sub[:60]))
        else:
            bad += 1
            print('FAIL L%-4d 期望含 %r' % (ln, sub[:60]))
            print('          实际: %r' % got[:160])

    # 坐标系守卫：L470（raw-LF）绝不能再是 Radius 表头
    if '04 点云计算：Radius' in lines[469]:
        print('FAIL raw-LF 的 L470 出现了 Radius 表头 —— 换行口径变了，本表作废，需重建')
        bad += 1
    else:
        print('OK   坐标系守卫：raw-LF L470 = %r（不是 Radius 表头）' % lines[469][:50])

    # 说明：在 io.open 默认空间里 L470 确实等于表头，这是"两套行号"的来源，不是错误
    import io as _io
    uni = _io.open(STMT, encoding='utf-8').read().split('\n')
    if '04 点云计算：Radius' in uni[469]:
        print('OK   已知口径差：io.open 默认空间的 L470 是 Radius 表头（= raw-LF 的 L242），符合 §0 的记录')
    else:
        print('WARN io.open 默认空间 L470 不再是表头 —— STATEMENT_MAP §0 的描述需要更新')

    print('\nRESULT: %s (%d 条断言)' % ('PASS' if bad == 0 else 'FAIL', len(CLAUSES)))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
