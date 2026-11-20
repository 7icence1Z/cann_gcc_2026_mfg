# -*- coding: utf-8 -*-
import io

p = 'build/research/secgate/mk_notes.py'
s = io.open(p, encoding='utf-8', newline='').read()

# 1) 把新加进去的全角引号换回 ASCII 双引号（与全文一致；脚本里写 " 不需要转义）
n1 = s.count('\u201c') + s.count('\u201d')
print('fullwidth quotes:', n1)
s = s.replace('\u201c', '"').replace('\u201d', '"')

# 2) §4 风险注释补 c2/c8 下行尾巴（原来那次没写盘）
old = 'w(\'* \u82e5 \u00a73.2 \u7684**\u5206\u89e3\u4e59**\u6210\u7acb\uff08`arm = 1.46`\uff09\uff0c\u4e09\u683c\u4f1a\u843d\u5728 **1.0\u20131.46\u00d7** \u53d8\u6162\u533a \u21d2 \u89c1 \u00a77.9\u3002\')'
print('bullet:', s.count(old))
if s.count(old) != 1:
    raise SystemExit('MISS bullet')
new = old + '\n' + (
    "w('* **c2/c8 的下行尾巴**：若它们其实是\"小 K + 早退\"（`P/visits ≈ 13`），真机 `arm` 下会到 **4–5×**')\n"
    "w('  （§6.3 / §7.2）。`[0.85, 1.25]` 是主押注，`> 2.0` 明确算落空 ⇒ 走 §5 B3 的工作量门。')")
s = s.replace(old, new)

io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('ok')
