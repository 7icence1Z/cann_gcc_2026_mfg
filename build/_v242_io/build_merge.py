# -*- coding: utf-8 -*-
"""构建 v242-robust：v218 底座 + v241(bf16) verbatim + v236(D通用) verbatim + v235(bx兜底) verbatim，
两个必须合成的并联点（dispatch 3x3、Generic 解码吃 DT）显式写出并记录行号。"""
import io, os, re, hashlib

BASE = 'ops/radius/v218-wrapscan'
V235 = 'ops/radius/v235-bxfallback'
V236 = 'ops/radius/v236-dgeneric'
V241 = 'ops/radius/v241-bf16'
DST = 'ops/radius/v242-robust'

FILES = ['op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
         'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']


def rd(p):
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        t = f.read()
    assert '\r' not in t, 'CR in ' + p
    return t


def wr(p, t):
    assert '\r' not in t
    d = os.path.dirname(p)
    if d and not os.path.isdir(d):
        os.makedirs(d)
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(t)


log = []


def note(s):
    log.append(s)
    print(s)


# ------------------------------------------------------------------ 1. kernel
m = rd(os.path.join(V241, 'op_kernel/radius.cpp'))          # v218 + bf16 hunks（verbatim）
v236 = rd(os.path.join(V236, 'op_kernel/radius.cpp'))

# -- 1a. 把 v236 的「通用 D 路径」整块 verbatim 插到 RadiusScanQuery 之前
ANCHOR = '// 一条查询的完整扫描：从 xb 起'
assert m.count(ANCHOR) == 1 and v236.count(ANCHOR) == 1
MK = '// ======== [v236] 通用 D 路径（运行期 D'
gen = v236[v236.index(MK):v236.index(ANCHOR)]
assert gen.endswith('========\n\n'), repr(gen[-40:])
m = m.replace(ANCHOR, gen + ANCHOR, 1)
note('CE-0  v236 通用D块 verbatim 插入：%d 行' % gen.count('\n'))

# -- 1b. CE-2：通用 D 路径的解码必须吃 DT（0=f32, 1=f16, 2=bf16）
n = m.count('template <bool FP16>')
assert n == 3, n
m = m.replace('template <bool FP16>', 'template <uint32_t DT>')

old_if = """    float d2 = 0.0f;
    if (FP16) {
        __gm__ uint16_t *p = reinterpret_cast<__gm__ uint16_t *>(xbase) + j * d;
        __gm__ uint16_t *q = reinterpret_cast<__gm__ uint16_t *>(yrow);
        for (int64_t t = 0; t < d; ++t) {
            const float a = RadiusHalf2Float(p[t]) - RadiusHalf2Float(q[t]);
            d2 = d2 + a * a;
        }
    } else {"""
new_if = """    float d2 = 0.0f;
    if (DT == 1u || DT == 2u) {
        __gm__ uint16_t *p = reinterpret_cast<__gm__ uint16_t *>(xbase) + j * d;
        __gm__ uint16_t *q = reinterpret_cast<__gm__ uint16_t *>(yrow);
        for (int64_t t = 0; t < d; ++t) {
            const float xv = (DT == 1u) ? RadiusHalf2Float(p[t]) : RadiusBf16ToFloat(p[t]);
            const float yv = (DT == 1u) ? RadiusHalf2Float(q[t]) : RadiusBf16ToFloat(q[t]);
            const float a = xv - yv;
            d2 = d2 + a * a;
        }
    } else {"""
assert m.count(old_if) == 1
m = m.replace(old_if, new_if, 1)

assert m.count('RadiusDist2Generic<FP16>') == 1
m = m.replace('RadiusDist2Generic<FP16>', 'RadiusDist2Generic<DT>', 1)
assert m.count('RadiusScanQueryGeneric<FP16>') == 1
m = m.replace('RadiusScanQueryGeneric<FP16>', 'RadiusScanQueryGeneric<DT>', 1)
old_el = '    const int64_t elem = FP16 ? 2 : 4;   // 每个坐标占的字节数（fp16 / fp32）'
new_el = '    const int64_t elem = (DT == 0u) ? 4 : 2;   // 每个坐标占的字节数（f32 / f16,bf16）'
assert m.count(old_el) == 1
m = m.replace(old_el, new_el, 1)
note('CE-2  Generic 模板 bool FP16 -> uint32_t DT（3 处）+ bf16 解码分支 + elem')
_gen_now = m.split(ANCHOR)[0].split(MK)[-1]
_left = [ln for ln in _gen_now.split('\n') if 'FP16' in ln and not ln.lstrip().startswith('//')]
assert not _left, _left

# -- 1c. CE-3：v235 的 bx 兜底必须同样覆盖 Generic 里的那份 xb/xe 拷贝
old_xb = """            } else {
                xb = 0;
                xe = 0;
            }"""
new_xb = """            } else {
                // [v235] b >= bx（只可能来自 by > bx 的违约输入）：不再整批清空，
                //   退回全量环绕（起点 0）。此处**不读 a.px[b]**（b 已越界）。
                xb = 0;
                xe = a.n;
            }"""
cnt = m.count(old_xb)
assert cnt == 2, cnt          # 模板路径 + Generic 路径各一份
m = m.replace(old_xb, new_xb)
note('CE-3  v235 兜底 verbatim x%d（模板路径 + Generic 路径）' % cnt)

# -- 1d. CE-1：dispatch 合成 3(dt) x 3(D)
start_mark = '    // [v241] dtype 三态分派'
i0 = m.index(start_mark)
i1 = m.index('\n}\n', i0)                      # Process 的收尾 '}'
old_disp = m[i0:i1 + 1]
assert 'RadiusRunRange<3, 0u>' in old_disp and 'const bool d3' in old_disp

c236_lines = []
l236 = v236.split('\n')
for k, ln in enumerate(l236):
    if '三态分派（底座只有两态' in ln:
        c236_lines = l236[k:k + 3]
        break
assert len(c236_lines) == 3, c236_lines

new_disp = old_disp.replace('    const bool d3 = (td_.d == 3u);',
                            '\n'.join(c236_lines) + '\n'
                            '    const bool twoD = (td_.d == 2u);\n'
                            '    const bool threeD = (td_.d == 3u);', 1)
for tag in ('2u', '1u', '0u'):
    pat = ('        if (d3) { RadiusRunRange<3, %s>(args_); } '
           'else { RadiusRunRange<2, %s>(args_); }' % (tag, tag))
    rep = ('        if (twoD) { RadiusRunRange<2, %s>(args_); }\n'
           '        else if (threeD) { RadiusRunRange<3, %s>(args_); }\n'
           '        else { RadiusRunRangeGeneric<%s>(args_, static_cast<int64_t>(td_.d)); }'
           % (tag, tag, tag))
    assert new_disp.count(pat) == 1, tag
    new_disp = new_disp.replace(pat, rep, 1)
assert 'if (d3)' not in new_disp and 'const bool d3' not in new_disp
m = m[:i0] + new_disp + m[i1 + 1:]
note('CE-1  dispatch 合成：dt(0/1/2) x D(2/3/other) 共 9 个分支')

wr(os.path.join(DST, 'op_kernel/radius.cpp'), m)

# ------------------------------------------------------------------ 2. 其余文件
for f in ('op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp'):
    wr(os.path.join(DST, f), rd(os.path.join(V241, f)))
    note('COPY  %-32s <- v241-bf16 (verbatim)' % f)

for f in ('CMakeLists.txt', 'README.md', 'op_kernel/CMakeLists.txt'):
    t = rd(os.path.join(BASE, f))
    wr(os.path.join(DST, f), t)
    note('COPY  %-32s <- v218-wrapscan (verbatim)' % f)

# op_host/CMakeLists.txt：v218 是 CRLF（24 处），v241 已是 LF，内容逐字节相同
t218 = io.open(os.path.join(BASE, 'op_host/CMakeLists.txt'), 'rb').read().decode('utf-8').replace('\r\n', '\n')
t241 = rd(os.path.join(V241, 'op_host/CMakeLists.txt'))
assert t218.replace('\r\n', '\n') == t241
wr(os.path.join(DST, 'op_host/CMakeLists.txt'), t241)
note('COPY  %-32s <- v241-bf16 (内容同 v218，但 LF)' % 'op_host/CMakeLists.txt')

# ------------------------------------------------------------------ 3. 自检
print('---- 自检 ----')
for f in FILES:
    p = os.path.join(DST, f)
    b = io.open(p, 'rb').read()
    assert b.count(b'\r\n') == 0 and b.count(b'\r') == 0, f
    print('%-34s %6d B  crlf=0  md5=%s' % (f, len(b), hashlib.md5(b).hexdigest().upper()))
tot = sum(os.path.getsize(os.path.join(DST, f)) for f in FILES)
print('4 文件合计 %d B' % tot)
wr('build/_v242_io/build_log.txt', '\n'.join(log) + '\n')
