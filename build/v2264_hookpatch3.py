# -*- coding: utf-8 -*-
"""注入点定死：声明必须插在**钩子所在那个函数**（a3）之前的最近一处签名（a2）前面。"""
import io

P = r'build\v2264_stream.py'
t = io.open(P, encoding='utf-8', newline='').read()

a = """    _n2 = core.count(_a2)
    assert _n2 >= 1, 'RadiusRunRange 签名变了'
    _p2 = core.rfind(_a2)   # 最后一次 = 定义（前面还有同签名的前向声明）
    core = (core[:_p2] + 'template <int DD, bool FP16> __attribute__((noinline)) '
            'bool RadiusC3Stream(const RadiusCoreArgs &a);\\n\\n' + core[_p2:])"""
b = """    _a3 = '#ifdef RADIUS_HAVE_VEC\\n    if constexpr (SMALL_US) {'
    assert core.count(_a3) == 1, 'RadiusRunRange 首句变了'
    _i3 = core.index(_a3)
    _p2 = core.rfind(_a2, _i3)          # 钩子所在函数的签名（不是后面那个转发重载）
    assert _p2 >= 0, 'RadiusRunRange 签名变了'
    core = (core[:_p2] + 'template <int DD, bool FP16> __attribute__((noinline)) '
            'bool RadiusC3Stream(const RadiusCoreArgs &a);\\n\\n' + core[_p2:])"""
assert t.count(a) == 1
t = t.replace(a, b)

# 原来的 a3 替换段要复用上面算好的 _a3/_i3，避免重复定义
a2 = """    _a3 = '#ifdef RADIUS_HAVE_VEC\\n    if constexpr (SMALL_US) {'
    assert core.count(_a3) == 1, 'RadiusRunRange 首句变了'
    core = core.replace(_a3, '#ifdef RADIUS_HAVE_VEC\\n' + _hook + '    if constexpr (SMALL_US) {')"""
b2 = """    assert _hook.strip(), '钩子文件是空的'
    core = core.replace(_a3, '#ifdef RADIUS_HAVE_VEC\\n' + _hook + '    if constexpr (SMALL_US) {')"""
assert t.count(a2) == 1
t = t.replace(a2, b2)

io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
print('ok %d B' % len(open(P, 'rb').read()))
