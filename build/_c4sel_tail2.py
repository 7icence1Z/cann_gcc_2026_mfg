# -*- coding: utf-8 -*-
"""一次性：NOTE_EV_TAIL 补一句 DIFF 的 tok 数逐次浮动。"""
import io

P = 'build/c4sel_mkpgate.py'
s = io.open(P, encoding='utf-8', newline='').read()

a = "                '- \\u26a0\\ufe0f 本机 `DIFF` 只证「闸开了」，**不证任何 µs**；本机无 `DataCopyPad` 时序模型。\\n')"
b = ("                '- \\u26a0\\ufe0f 本机 `DIFF` 只证「闸开了」，**不证任何 µs**；本机无 `DataCopyPad` 时序模型。\\n'\n"
     "                '- `DIFF` 后面的 tok 数**逐次浮动**（同一二进制两次跑可差 0.7 %，失配查询在 40 核间分配不固定）'\n"
     "                '⇒ 只当方向指示，别当量化指标。\\n')")
assert s.count(a) == 1, 'anchor'
s = s.replace(a, b)
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('ok')
