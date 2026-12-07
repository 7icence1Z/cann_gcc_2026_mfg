# -*- coding: utf-8 -*-
"""加"排除本地 Cast 模拟"的全局干净计数 g_get_clean / g_set_clean。"""
import io
p = r'build\c6own\t4_get_census.py'
t = io.open(p, encoding='utf-8').read()

old = "'static long long g_get_t4 = 0;\\n'"
new = ("'static long long g_get_t4 = 0;\\n'\n"
       "    'static long long g_set_clean = 0;\\n'\n"
       "    'static long long g_get_clean = 0;\\n'")
assert t.count(old) == 1
t = t.replace(old, new)

# shim：干净计数（不分作用域，只排除 Cast 模拟）
for kind in ('get', 'set'):
    ifa = '__atomic_fetch_add(&g_%s_t4' % kind
    assert ifa in t
t = t.replace('if (g_zt4 && !g_zcast) { __atomic_fetch_add(&g_get_t4',
              'if (!g_zcast) { __atomic_fetch_add(&g_get_clean, 1, __ATOMIC_RELAXED); }\n'
              ' if (g_zt4 && !g_zcast) { __atomic_fetch_add(&g_get_t4')
t = t.replace('if (g_zt4 && !g_zcast) { __atomic_fetch_add(&g_set_t4',
              'if (!g_zcast) { __atomic_fetch_add(&g_set_clean, 1, __ATOMIC_RELAXED); }\n'
              ' if (g_zt4 && !g_zcast) { __atomic_fetch_add(&g_set_t4')

# 打印
old = "'    fprintf(stderr, \"CEN t4=%lld k32=%lld qsum=%lld get_t4=%lld set_t4=%lld'"
new = ("'    fprintf(stderr, \"CEN t4=%lld k32=%lld qsum=%lld get_t4=%lld set_t4=%lld'\n"
       "    ' get_clean=%lld set_clean=%lld'")
assert t.count(old) == 1
t = t.replace(old, new)
old = "'        g_t4, g_k32, g_qsum, g_get_t4, g_set_t4,\\n'"
new = "'        g_t4, g_k32, g_qsum, g_get_t4, g_set_t4, g_get_clean, g_set_clean,\\n'"
assert t.count(old) == 1
t = t.replace(old, new)
io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
print('patched clean counters')
