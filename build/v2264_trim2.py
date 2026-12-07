# -*- coding: utf-8 -*-
"""体积手术 ②：把本机脚手架彻底搬出交付包。

1) 删掉 `RadiusC3Stream` 的前向声明 + `RadiusRunRange` 里的 `RADIUS_C3_STREAM_LOCAL_ENTRY` 钩子
   （改由 `build/v2264_stream.py` 在 compose() 里文本注入 —— 包里从此**零脚手架残留**）。
2) 删掉 `[v2264gate]` 诊断 fprintf（门已被 22/22 证明，不再需要）。
3) `[v2264]` 统计行只留门禁真正解析的 5 个字段。
"""
import io

P = r'ops\radius\v2264-c3-stream\op_kernel\radius.cpp'
txt = io.open(P, encoding='utf-8', newline='').read()
lines = txt.split('\n')
n0 = len('\n'.join(lines).encode('utf-8'))

# ---- 1) 前向声明 ----
a = ("// [v2264] 前向声明：c3 流式私有池臂（定义在 `RadiusGlobalCSR` 之后）\n"
     "template <int DD, bool FP16> __attribute__((noinline)) bool RadiusC3Stream(const RadiusCoreArgs &a);\n"
     "\n"
     "template <int DD, bool FP16, bool SMALL_US = false, bool USE_CSR = false>\n"
     "__aicore__ inline void RadiusRunRange(")
b = ("template <int DD, bool FP16, bool SMALL_US = false, bool USE_CSR = false>\n"
     "__aicore__ inline void RadiusRunRange(")
assert txt.count(a) == 1, '前向声明锚点变了'
txt = txt.replace(a, b)

# ---- 2) 本机钩子 ----
i = txt.index('#ifdef RADIUS_C3_STREAM_LOCAL_ENTRY')
j = txt.index('#endif\n', txt.index('            if (RadiusC3Stream<2, true>(a)) { return; }')) + len('#endif\n')
hook = txt[i:j]
assert 'RadiusC3Stream<2, true>(a)' in hook and len(hook.split('\n')) < 25, '钩子形状变了'
txt = txt[:i] + txt[j:]
io.open('build/v2264_hook.txt', 'w', encoding='utf-8', newline='\n').write(hook)

# ---- 3) [v2264gate] ----
lines = txt.split('\n')
k = next(x for x, l in enumerate(lines) if '[v2264gate]' in l)
s = k
while not lines[s].lstrip().startswith('#if'):
    s -= 1
e = k
while not lines[e].lstrip().startswith('#endif'):
    e += 1
del lines[s:e + 1]
txt = '\n'.join(lines)

# ---- 4) 统计行压缩 ----
i = txt.index('#ifdef RADIUS_C3_STREAM_STATS\n    fprintf(stderr, "[v2264]')
j = txt.index('#endif', i) + len('#endif')
newst = ('#ifdef RADIUS_C3_STREAM_STATS\n'
         '    fprintf(stderr, "[v2264] bid=%d/%d poolN=%d trunc=%d nq=%d nqMax=%d\\n",\n'
         '           (int)a.bid, (int)bn, (int)poolN, (int)trunc, (int)nqTot, (int)nqMax);\n'
         '#endif')
txt = txt[:i] + newst + txt[j:]

io.open(P, 'w', encoding='utf-8', newline='\n').write(txt)
raw = open(P, 'rb').read()
print('kernel: %d -> %d B (delta %d) ; CRLF=%d' % (n0, len(raw), len(raw) - n0, raw.count(b'\r\n')))
print('hook saved to build/v2264_hook.txt : %d B' % len(hook.encode('utf-8')))
