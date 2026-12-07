# -*- coding: utf-8 -*-
"""v2154 修正 3：`segA` 支的 `d2` 必须按 **int32** 读。

现场：`build/v2154_verify.py` 差分发现 `c2-bx4by4-k32` / `c2-bx4by4-dense` 两格与 v2136 不一致。
根因：`GatherMask` 是**逐位搬运**，源从 v2136 的 `ixf`（float 位型 = 浮点 j）换成 `ixi32`（整数 j）之后，
`d2` 里的位型变成**整数 j**，而 `segA` 支的二分与发布仍用 `d2.GetValue(...)`（按 float 解释）⇒ 读到 1.4e-45 之流，
二分与三区序全乱。修法：`segA` 支里所有 `d2` 的标量读都改走 `ReinterpretCast<int32_t>()`（整数比较，语义更硬）。
"""
import io

P = 'ops/radius/v2154-us4-turbo/op_kernel/radius.cpp'
s = io.open(P, encoding='utf-8', newline='').read()


def rep(old, new, cnt=1):
    global s
    n = s.count(old)
    assert n == cnt, '命中 %d 次（期望 %d）: %r' % (n, cnt, old[:80])
    s = s.replace(old, new)


D = 'd2.ReinterpretCast<int32_t>().GetValue'
rep('                    o1i.SetValue(rowOff + (uint32_t)nSl, (int32_t)d2.GetValue(base + (uint32_t)s));',
    '                    o1i.SetValue(rowOff + (uint32_t)nSl, %s(base + (uint32_t)s));' % D)
rep('                o1i.SetValue(rowOff + (uint32_t)nSl, (int32_t)d2.GetValue(base + (uint32_t)s));',
    '                o1i.SetValue(rowOff + (uint32_t)nSl, %s(base + (uint32_t)s));' % D, 2)
rep('                    if ((int64_t)d2.GetValue(base + (uint32_t)mid) < xb) { lo2 = mid + 1; } else { hi2 = mid; }',
    '                    if ((int64_t)%s(base + (uint32_t)mid) < xb) { lo2 = mid + 1; } else { hi2 = mid; }' % D)
rep('                    if ((int64_t)d2.GetValue(base + (uint32_t)mid) < xbe) { lo2 = mid + 1; } else { hi2 = mid; }',
    '                    if ((int64_t)%s(base + (uint32_t)mid) < xbe) { lo2 = mid + 1; } else { hi2 = mid; }' % D)
assert '\r\n' not in s
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('OK  %d B' % len(s.encode('utf-8')))
