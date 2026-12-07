# -*- coding: utf-8 -*-
"""把 RadiusCsrCidCombine 挪到 RadiusCsrPrefixVec **之前**：
冻结脚本 gate_v2071_csr.py L313-319 用 t[k:m] 切 [PrefixVec, RadiusGlobalCSR) 编译单元测试，
落在这段里的新函数会被极简 _STUB（无 CAST_NONE / 无 Muls）编译 ⇒ 必须挪到切片外。"""
import io

P = 'ops/radius/v2090-f3-s24-scalar/op_kernel/radius.cpp'
t = io.open(P, encoding='utf-8', newline='').read()
assert '\r\n' not in t
n0 = len(t)

HEAD = '// ===== [v2090 \u00b7 F3] \u683c\u53f7\u5408\u6210\uff08\u5411\u91cf\u57df\uff09'
i = t.index(HEAD)
j = t.index('template <int DD, bool FP16, class SyncFn>', i)
block = t[i:j]                       # helper 注释 + 函数 + 尾部空行
assert 'RadiusCsrCidCombine' in block and 'RadiusGlobalCSR' not in block
t = t[:i] + t[j:]

anchor = 'template <int DD>\n__aicore__ inline void RadiusCsrPrefixVec'
assert t.count(anchor) == 1
# 挪过去后紧跟 PrefixVec，删除原位置的尾部空行已在 block 里保留 ⇒ 这里补一个空行分隔
t = t.replace(anchor, block + '// ---- \u6807\u91cf\u7b26\u53f7\u524d\u7f00\u548c\uff08\u5df2\u5224\u9898\u9a8c\u8bc1\uff0cF3 \u4e0d\u52a8\uff09----\n' + anchor)

assert '\r\n' not in t
assert t.count('RadiusCsrCidCombine<DD>') == 4
assert t.count('__aicore__ inline void RadiusCsrCidCombine') == 1
io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
print('bytes %d -> %d lines %d' % (n0, len(t), t.count('\n') + 1))
