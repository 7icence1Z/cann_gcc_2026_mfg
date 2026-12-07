# -*- coding: utf-8 -*-
"""修 v2311 的一个真 bug：`over = false` 在 pass1 结尾也执行，把 pass1 的 over 清掉了，
导致「截断但投票通过」⇒ 臂返回 true 而输出错（本地 gold DIFF）。只在 pass0 结尾清。"""
import io

PKG = r'ops/radius/v2311-flat-narrow/op_kernel/radius.cpp'
GEN = r'build/v2311_mk.py'

OLD = ("    if (!anyTr) { break; }        // 本核没截断 => 就地收工（pass0 是常态）\n"
       "    over = false;                 // 截断倒致的 over 不算数，切细重跑一遍\n")
NEW = ("    if (!anyTr) { break; }        // 本核没截断 => 就地收工（pass0 是常态）\n"
       "    if (pass == 0) { over = false; }   // 只有还会重跑才清；pass1 的 over 必须留到投票\n")

for p in (PKG, GEN):
    mode = 'py' if p.endswith('.py') else 'cpp'
    s = io.open(p, encoding='utf-8', newline='').read()
    if mode == 'cpp':
        assert s.count(OLD) == 1, s.count(OLD)
        s = s.replace(OLD, NEW)
    else:
        # 生成器里是 python 字符串拼接，逐段替换即可
        a = "    '    over = false;                 // 截断倒致的 over 不算数，切细重跑一遍\\n'\n"
        b = "    '    if (pass == 0) { over = false; }   // 只有还会重跑才清；pass1 的 over 必须留到投票\\n'\n"
        assert s.count(a) == 1, s.count(a)
        s = s.replace(a, b)
    io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
    print('patched', p)
