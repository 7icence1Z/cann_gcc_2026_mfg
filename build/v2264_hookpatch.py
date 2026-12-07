# -*- coding: utf-8 -*-
"""把本机钩子从交付包搬到 harness（compose 时文本注入）。

包里从此**零脚手架字符**；本机仍能跑到本臂（否则 `进核=0` 会立刻暴露）。
"""
import io

P = r'build\v2264_stream.py'
t = io.open(P, encoding='utf-8', newline='').read()

anch = "    core = ab.SIM.extract_core(KERNEL)"
assert t.count(anch) == 1
inject = anch + '''
    # 本机脚手架 ④（v2264 体积手术后）：交付包里已**零脚手架**（钩子与前向声明都搬到这里注入）。
    #   平台编译根本不经过本脚本 ⇒ 交付文件里没有任何测试钩子残留。
    _hook = io.open(os.path.join(HERE, 'v2264_hook.txt'), encoding='utf-8', newline='').read()
    _a2 = ('template <int DD, bool FP16, bool SMALL_US = false, bool USE_CSR = false>\\n'
           '__aicore__ inline void RadiusRunRange(')
    assert core.count(_a2) == 1, 'RadiusRunRange 签名变了'
    core = core.replace(_a2, 'template <int DD, bool FP16> __attribute__((noinline)) '
                              'bool RadiusC3Stream(const RadiusCoreArgs &a);\\n\\n' + _a2)
    _a3 = '#ifdef RADIUS_HAVE_VEC\\n    if constexpr (SMALL_US) {'
    assert core.count(_a3) == 1, 'RadiusRunRange 首句变了'
    core = core.replace(_a3, '#ifdef RADIUS_HAVE_VEC\\n' + _hook + '    if constexpr (SMALL_US) {')'''
t = t.replace(anch, inject)

io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
raw = open(P, 'rb').read()
print('harness patched: %d B CRLF=%d' % (len(raw), raw.count(b'\r\n')))
