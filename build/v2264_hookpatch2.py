# -*- coding: utf-8 -*-
"""修 harness 的注入点：`RadiusRunRange` 有前向声明 + 定义两处，只往**定义**（最后一次）前插。"""
import io

P = r'build\v2264_stream.py'
t = io.open(P, encoding='utf-8', newline='').read()

a = """    assert core.count(_a2) == 1, 'RadiusRunRange 签名变了'
    core = core.replace(_a2, 'template <int DD, bool FP16> __attribute__((noinline)) '
                              'bool RadiusC3Stream(const RadiusCoreArgs &a);\\n\\n' + _a2)"""
b = """    _n2 = core.count(_a2)
    assert _n2 >= 1, 'RadiusRunRange 签名变了'
    _p2 = core.rfind(_a2)   # 最后一次 = 定义（前面还有同签名的前向声明）
    core = (core[:_p2] + 'template <int DD, bool FP16> __attribute__((noinline)) '
            'bool RadiusC3Stream(const RadiusCoreArgs &a);\\n\\n' + core[_p2:])"""
assert t.count(a) == 1, '找不到待修段'
t = t.replace(a, b)

io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
print('ok %d B' % len(open(P, 'rb').read()))
