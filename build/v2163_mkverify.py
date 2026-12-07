# -*- coding: utf-8 -*-
"""由 build/v2158_verify.py 派生 build/v2163_verify.py（父包换成 v2136，对齐表换成 v2163 的 5 个新增调用点）。"""
import io, os, sys, re

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
src_p = os.path.join(HERE, "v2158_verify.py")
dst_p = os.path.join(HERE, "v2163_verify.py")
s = io.open(src_p, encoding="utf-8").read()

# ---- 1. 包名 / 输出目录 / 计数器名 ----
s = s.replace("'v2154-us4-turbo'", "'v2136-c2-thin-unlock'")
s = s.replace("'v2158-us4-deep'", "'v2163-us4-clean'")
s = s.replace("'v2158_verify'", "'v2163_verify'")
s = s.replace("g_v2158_direct", "g_v2163_direct")
s = s.replace("[v2158_verify]", "[v2163_verify]")
s = s.replace("[v2158", "[v2163")
s = s.replace("build/v2158_verify.py", "build/v2163_verify.py")
s = s.replace("build\\\\v2158_verify.py", "build\\\\v2163_verify.py")
s = s.replace("**父包 v2154**", "**父包 v2136**")
s = s.replace("v2158-us4-deep 专项对拍", "v2163-us4-clean 专项对拍")

# ---- 2. ALIGN_OK 整块替换（v2163 新增向量写调用点 = 5 个，实测枚举得到）----
i0 = s.index("ALIGN_OK = {")
i1 = s.index("VW = (", i0)
NEWTAB = '''ALIGN_OK = {
    'Duplicate(mkpi, (int32_t)-1, 32u);':
        ('STRUCT', 'dst = mkpi 基址(oMKP) + 0；len = 32 int32 = 4 整粒 32 B'),
    'Duplicate(cS[(uint32_t)(q0 * kk8)], -1.0f, (uint32_t)(rem * kk8i));':
        ('STRUCT', 'dst off = q0*kk8（kk8 = ceil8(k)）；len = rem*kk8i'
                   ' ⇒ 起址与长度都是 8 float = 32 B 的倍数'),
    'if (ch > 0) { Adds(cS[rowOff], d2[base], 0.0f, (int32_t)ch); }':
        ('GATED', 'dst off = rowOff = (q0+t)*kk8 结构对齐；ch 由 alOK 闸（%8==0）'),
    'if (nb > 0) { Adds(cS[rowOff + (uint32_t)ch], d2[base + (uint32_t)s0], 0.0f, (int32_t)nb); }':
        ('GATED', 'rowOff+ch / base+s0；ch、s0、nb 三个都由 alOK 闸'),
    'if (nc > 0) { Adds(cS[rowOff + (uint32_t)(ch + nb)], d2[base], 0.0f, (int32_t)nc); }':
        ('GATED', 'rowOff+ch+nb / base；ch、nb、nc 由 alOK 闸'),
}
'''
s = s[:i0] + NEWTAB + s[i1:]

# ---- 3. 兜底分支取证改成"按花括号配平"（v2163 的 else 缩进 12 格）----
old = "    body = kern[iB:kern.index('\\n    }\\n', iB)]"
assert old in s, "兜底分支截取行未找到"
new = """    #   [v2163] 兜底分支按花括号配平截取（v2163 的 `} else {` 缩进 12 格，不能按 4 格收尾找）
    k2 = kern.index('{', iB) + 1
    dep = 1
    while k2 < len(kern):
        if kern[k2] == '{':
            dep += 1
        elif kern[k2] == '}':
            dep -= 1
            if dep == 0:
                break
        k2 += 1
    body = kern[iB:k2]"""
s = s.replace(old, new)

# 闸门断言：v2163 的 GATED 调用点带 `if (xx > 0) { ` 前缀 ⇒ 用去掉前缀后的子串在内核里找
s = s.replace("""    for t in gated:
        p = kern.find(t)""", """    for t in gated:
        core = t
        if core.startswith('if ('):
            core = core[core.index('{') + 2:].rstrip(' }')
        p = kern.find(core)""")
s = s.replace("""        sum(1 for t in gated if iA < kern.find(t) < iB), len(gated)))""",
              """        sum(1 for t in gated if iA < kern.find(t[t.index('{') + 2:].rstrip(' }') if t.startswith('if (') else t) < iB),
            len(gated)))""")

io.open(dst_p, "w", encoding="utf-8", newline="\n").write(s)
print("[ok] 写出 %s  %d B" % (dst_p, len(s.encode("utf-8"))))
for must in ("'v2136-c2-thin-unlock'", "'v2163-us4-clean'", "rem * kk8i", "g_v2163_direct"):
    assert must in s, must
print("[ok] 自检通过")
