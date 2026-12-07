# -*- coding: utf-8 -*-
"""把 2209-2212 那段（被 PowerShell 剥掉反引号、残留 TAB）换成干净注释 + NOPACK 诊断支。"""
import io, re

p = 'ops/radius/v2003-c4c5-xband/op_kernel/radius.cpp'
s = io.open(p, encoding='utf-8').read()

pat = re.compile(
    r'[ \t]*//[ \t]*bMax = 8[^\n]*\n'          # 第一行（反引号被剥成 TAB 的注释）
    r'[ \t]*//[ \t]*再用[^\n]*\n'
    r'[ \t]*RadiusCellExactFast<DD>\(a,u,epoch,first,gn,gcn, gX,gY,gZ,gid, &qi, goff\[b\],\n'
    r'[ \t]*8\);\n'
)

new = (
    '        //   tbMax = 8\uff1a\u51fd\u6570\u5185\u90e8\u5148\u6309 4096/al \u94b3\uff08tt = Tb*al <= 4096 \u662f dB/tB \u7684\u5bb9\u91cf\u754c\uff09\uff0c\n'
    '        //   \u518d\u7528 tbMax \u94b3 \u21d2 \u4f20 8 \u53ea\u4f1a\u5728 al \u5c0f\u7684\u65f6\u5019\u628a\u6279\u5bbd\u62ac\u5230 8\uff08\u538b\u5b9e\u540e alG ~64 \u6b63\u662f\u8fd9\u79cd\uff09\uff0c\u6c38\u4e0d\u8d8a\u754c\u3002\n'
    '#ifdef V2003_XBAND_NOPACK\n'
    '        // \u8bca\u65ad\u652f\uff08**\u4e0d\u4ea4\u4ed8**\uff09\uff1a\u53ea\u8d70 qmap \u7ba1\u8def\u3001\u4e0d\u538b\u5b9e\uff08\u6bcf\u6876\u626b\u6574\u683c\u5019\u9009 = \u6b63\u786e\u4f46\u6162\uff09\n'
    '        //   \u21d2 \u7528\u6765\u5206\u79bb\u201c\u538b\u5b9e\u6570\u636e\u9519\u201d\u4e0e\u201c\u6620\u5c04\u9519\u201d\u3002\n'
    '        RadiusCellExactFast<DD>(a,u,epoch,first,gn,used, src0,src1,src2,src3, &qi, goff[b], 8);\n'
    '#else\n'
    '        RadiusCellExactFast<DD>(a,u,epoch,first,gn,gcn, gX,gY,gZ,gid, &qi, goff[b],\n'
    '                                8);\n'
    '#endif\n'
)

s2, n = pat.subn(new, s)
assert n == 1, n
io.open(p, 'w', encoding='utf-8', newline='\n').write(s2)

# 体检：不许再有 0x08/0x09/0x0B 等被反引号转义留下的控制字符
bad = [(i, hex(ord(c))) for i, c in enumerate(s2) if ord(c) < 0x20 and c not in '\n\t']
print('patched; ctrl-char count (excl \\n,\\t) =', len(bad))
print('tab-inside-comment lines:', sum(1 for L in s2.split('\n') if L.lstrip().startswith('//') and '\t' in L))
