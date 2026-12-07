# -*- coding: utf-8 -*-
# 把 v2260 时代的对齐门放宽（`RadiusC6XWin` × `o0&63u`）改造成 v2265+ 的形态
# （`RadiusGlobalCSR` × `(uint64_t)a.o0 & 63u`）；只改**测试 TU**，包不动。
import io
P = r'build\v2270_c6run.py'
s = io.open(P, encoding='utf-8', newline='').read()

old = (
"    # 桩里 c.xbuf/c.ybuf 只有 16 B 堆对齐 ⇒ 包内（正确保留的）32 B 门在本地必然挡住。\n"
"    # 只在测试 TU 的 RadiusC6XWin 函数体内放行这两道；包与真机门不动（老臂的同名门也不动）。\n"
"    ia = core.index('bool RadiusC6XWin')\n"
"    headc, fnc = core[:ia], core[ia:]\n"
"    for g in (GX, GY):\n"
"        assert fnc.count(g) == 1, '对齐门锚点 %d' % fnc.count(g)\n"
"        fnc = fnc.replace(g, '    // TEST-ONLY: 桩缓冲 16 B 对齐，跳过此门（包内保留）')\n"
"    core = headc + fnc\n"
)
new = (
"    # [v2270] v2265+ 里臂改名 RadiusGlobalCSR，对齐门改成 (uint64_t)a.o0/o1 & 63u。\n"
"    # 桩缓冲不是 64 B 对齐 ⇒ 只在测试 TU 里放行这两道；包与真机门不动。\n"
"    ia = core.index('bool RadiusGlobalCSR')\n"
"    headc, fnc = core[:ia], core[ia:]\n"
"    for g in ('    if (((uint64_t)a.o0 & 63u) != 0ull) { return false; }',\n"
"              '    if (((uint64_t)a.o1 & 63u) != 0ull) { return false; }'):\n"
"        assert fnc.count(g) == 1, '对齐门锚点 %d' % fnc.count(g)\n"
"        fnc = fnc.replace(g, '    // TEST-ONLY: 桩缓冲非 64 B 对齐，跳过此门（包内保留）')\n"
"    core = headc + fnc\n"
)
assert s.count(old) == 1, s.count(old)
s = s.replace(old, new)
s = s.replace("iaa = core.index('bool RadiusC6XWin')", "iaa = core.index('bool RadiusGlobalCSR')")
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('align gate retargeted')
