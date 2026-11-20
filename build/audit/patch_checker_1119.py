# -*- coding: utf-8 -*-
"""把 DOC_AUDIT_1119.md 设成"引用白名单"（它是体检报告，必然要写出它统计到的症状字符串）。"""
import io
import os

ROOT = r'D:\cann_gcc_2026_mfg'
P = os.path.join(ROOT, 'build', 'audit', 'docs_check_final.py')

with io.open(P, 'r', encoding='utf-8', newline='') as f:
    t = f.read()

a1 = """            'build/audit/DOC_AUDIT_1119.md': {'待填'},"""
b1 = """            'build/audit/DOC_AUDIT_1119.md': {'待填', '顶部 🟢 块', '78 炮', '待填'},  # 体检报告：它就是在报告这些字符串"""
assert t.count(a1) == 1
t = t.replace(a1, b1)

a2 = """        if '\\ufffd' in txt and rel != 'ops/radius/v219-wraplocal/NOTES.md':"""
b2 = """        EXEMPT_FFFD = {
            'ops/radius/v219-wraplocal/NOTES.md',   # 内容本身在描述一段乱码
            'build/audit/DOC_AUDIT_1119.md',        # 体检报告，会写出 U+FFFD 这个字面
        }
        if '\\ufffd' in txt and rel not in EXEMPT_FFFD:"""
assert t.count(a2) == 1
t = t.replace(a2, b2)

with io.open(P, 'w', encoding='utf-8', newline='\n') as f:
    f.write(t)
print('checker 白名单已更新')
