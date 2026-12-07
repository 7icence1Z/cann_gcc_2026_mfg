# -*- coding: utf-8 -*-
"""修 _v2031_trim.py 的"最后一行缺换行"造成的 5 处注释/代码粘连。"""
import io

p = 'ops/radius/v2031-big-leap/op_kernel/radius.cpp'
t = open(p, encoding='utf-8').read()

# 每项 = 注释的最后一句（唯一）+ 紧跟的代码缩进（粘连后原样在注释行尾）
JOIN = [
    '\u6210\u6bd4\u4f8b\u4e0b\u964d\u3002',                     # A: ...按 kk 成比例下降。
    '\u4e0d\u6210\u7acb\uff09\u3002',                            # B: ...前提不成立）。
    '\u51fd\u6570\u4f53\u4ece\u4e0d\u8bfb `px`\u3002',           # C: ...函数体从不读 px。
    '\u6574\u6bb5 `(-1,-1)`\uff09\u3002',                        # D: ...整段 (-1,-1)）。
    '\uff08WA\uff09\u3002',                                      # E: ...实测 `0.81875`（WA）。
]
fixed = []
for suf in JOIN:
    n = t.count(suf)
    assert n >= 1, suf
    i = t.find(suf)
    while i >= 0:
        j = i + len(suf)
        # 该行剩余部分是否还有内容（非换行）
        k = t.find('\n', j)
        rest = t[j:k]
        if rest.strip() and not rest.strip().startswith('//'):
            t = t[:j] + '\n' + t[j:]
            fixed.append(rest.strip()[:60])
            # 重新定位该后缀（后续可能还有一处，比如同一句出现两次）
            i = t.find(suf, j + 1 + len(rest))
        else:
            i = t.find(suf, k + 1) if k > 0 else -1
print('fixed', len(fixed))
for f in fixed:
    print('  ', f)
assert '\r\n' not in t
open(p, 'w', encoding='utf-8', newline='\n').write(t)
print('size', len(t.encode('utf-8')))
