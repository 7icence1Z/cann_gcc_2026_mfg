# -*- coding: utf-8 -*-
# [v2597-c3vec] 收敛成单一落点后，探针去掉两条已删除代码的锚（`sink.Push` / `sink` 落盘）
import io

p = r'build/v2597_probe.py'
t = io.open(p, encoding='utf-8', newline='').read()
assert '\r\n' not in t
orig = t

old = """    # 3) 整行向量写
    ('                            sink.Push(qi, sel, a.o0, a.o1);',
     '                            __atomic_fetch_add(&g_v2597_row, 1, __ATOMIC_RELAXED);\\n'
     '                            sink.Push(qi, sel, a.o0, a.o1);'),
"""
assert t.count(old) == 1
t = t.replace(old, "")

old = """    # 5) 落盘笔数
    ('        DataCopyPad(g0, d0, {1u, (uint32_t)(tot * 8), 0u, 0u, 0u});',
     '        __atomic_fetch_add(&g_v2597_dma, 1, __ATOMIC_RELAXED);\\n'
     '        DataCopyPad(g0, d0, {1u, (uint32_t)(tot * 8), 0u, 0u, 0u});'),
"""
assert t.count(old) == 1
t = t.replace(old, "")

# `row` 计数器已无来源 ⇒ 注释改成「旧 GM 落点（已删，恒 0）」，判据仍看 ubrow
old = "'static long long g_v2597_row = 0;   // 整行向量写：提交的行数\\n'"
assert t.count(old) == 1
t = t.replace(old, "'static long long g_v2597_row = 0;   // 旧 GM 落点（单落点版已删，恒 0）\\n'")

io.open(p, 'w', encoding='utf-8', newline='').write(t)
print('probe anchors fixed %d -> %d B' % (len(orig.encode()), len(t.encode())))
