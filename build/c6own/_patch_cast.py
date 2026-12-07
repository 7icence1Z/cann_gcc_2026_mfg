# -*- coding: utf-8 -*-
"""屏蔽本地门禁里 `Cast` 的逐 lane 标量模拟（真机是向量指令），并让计数闭合。"""
import io
p = r'build\c6own\t4_get_census.py'
t = io.open(p, encoding='utf-8').read()

# 1) 声明抑制标志
old = "'static thread_local int g_zt4 = 0;\\nstatic long long g_t4 = 0;')"
new = ("'static thread_local int g_zt4 = 0;\\n"
       "static thread_local int g_zcast = 0;\\n"
       "namespace { struct CT4CastZ { CT4CastZ() { ++g_zcast; } ~CT4CastZ() { --g_zcast; } }; }\\n"
       "static long long g_t4 = 0;')")
assert t.count(old) == 1, 'DECL2 replace point'
t = t.replace(old, new)

# 2) 计数与归因都加 `!g_zcast` 抑制
t = t.replace("if (g_zt4) { __atomic_fetch_add(&g_get_t4",
              "if (g_zt4 && !g_zcast) { __atomic_fetch_add(&g_get_t4")
t = t.replace("if (g_zt4) { __atomic_fetch_add(&g_set_t4",
              "if (g_zt4 && !g_zcast) { __atomic_fetch_add(&g_set_t4")
t = t.replace("if (g_zt4) { g_ra_add", "if (g_zt4 && !g_zcast) { g_ra_add")

# 3) 在 Cast 模拟体入口插 RAII（只对本地 shim 生效的那两处重载）
CAST_TXT = [
    ('inline void Cast(LocalTensor<int64_t> dst, const LocalTensor<int32_t> &src, RoundMode, int32_t count)\n{\n',
     'CT4CastZ _cz;\n'),
    ('inline void Cast(LocalTensor<int32_t> dst, const LocalTensor<float> &src, RoundMode, int32_t count)\n{\n',
     'CT4CastZ _cz;\n'),
]
PATCH_CAST = '''
    for _sig, _ins in CAST_RAW:
        c = core.count(_sig)
        assert c == 1, 'Cast 模拟体锚点命中 %d 次: %s' % (c, _sig[:60])
        core = core.replace(_sig, _sig + '    ' + _ins)
'''
CAST_RAW = repr(CAST_TXT)

# 在 core 切片之前完成（Cast 补丁在 kernel 源码里、Tile4 函数体之外）
old = "    def instr(txt, sites):"
new = ("    CAST_RAW = %s\n" % CAST_RAW) + PATCH_CAST + "\n    def instr(txt, sites):"
assert t.count(old) == 1
t = t.replace(old, new)
io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
print('patched cast suppression')
