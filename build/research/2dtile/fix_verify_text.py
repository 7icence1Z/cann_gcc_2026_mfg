# -*- coding: utf-8 -*-
"""把 verify338.py 里那段**已过期**的解读换成现行说法（v338 不碰掩码位 ⇒ 两种位序都必须 OK）。"""
import io

P = r'D:\cann_gcc_2026_mfg\build\research\2dtile\verify338.py'
t = io.open(P, encoding='utf-8', newline='').read()

OLD = (
    "    log('  解读：ignSame=OFF 的格必须 OK（桩内写读自洽 => 与位序无关）；')\n"
)
# 用逐行定位代替整段字面匹配，避免全半角/箭头字符踩空
lines = t.split('\n')
idx = [i for i, l in enumerate(lines) if '解读' in l and 'ignSame=OFF' in l]
assert len(idx) == 1, idx
i = idx[0]
assert 'ignSame=ON' in lines[i + 1]
lines[i] = "    log('  解读（v338 现行实现 = 不碰掩码位，用 d2 值判 j==i 后再剔除）：两种位序都必须 OK')\n"
lines[i + 1] = ("    log('        —— 这正是「位序无关」的证明。若有人把 NOTES §2.2 改回「清掩码位」，'\n"
                "        'F44 / b17 两格会立刻在 MSB 变体上分岔 ⇒ 本项同时是回归探针。')")
t = '\n'.join(lines)
io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
print('verify338.py 解读已更新 ->', P)
