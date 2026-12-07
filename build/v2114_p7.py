# -*- coding: utf-8 -*-
import io
P = 'D:/cann_gcc_2026_mfg/ops/radius/v2114-c6-csr-true/op_kernel/radius.cpp'
t = io.open(P, encoding='utf-8').read()
NL = chr(10)
old = NL.join([
    '    const bool kAny = (DD == 2) && !FP16 && (a.k >= 3) && (a.k <= 63);',
    '    if (a.n < (kAny ? (int64_t)256 : (int64_t)4096) ||',
    '        a.m > (kAny ? (int64_t)163840 : (int64_t)131072)) { return false; }',
])
new = NL.join([
    '    // [v2114] 已把 n<=8192 / m<=163840 内联进 kAny 本身：kAny 是**附加**许可，',
    '    //   绝不能遮蔽父包的旧门（v2114 早期版本把 k>=32 且 n>8192 的形状挤掉了：',
    '    //   rg-c4-k32-m8k 从 hit=1 退化成 ok=0，40 线程回归集当场抓到）。',
    '    const bool kAny = (DD == 2) && !FP16 && (a.k >= 3) && (a.k <= 63) &&',
    '                      (a.n >= 256) && (a.n <= 8192) && (a.m <= 163840);',
])
if t.count(old) != 1:
    raise SystemExit('A hit %d' % t.count(old))
t = t.replace(old, new)
old2 = NL.join([
    '    if (kAny) {',
    '        if (a.n > 8192) { return false; }',
    '    } else if (kW) {',
    '        if (!((DD == 2) && !FP16 && a.k >= 9 && a.k <= 31 && a.n >= 4096 && a.n <= 8192)) { return false; }',
    '    } else if (((((DD == 2) && FP16) ? (a.k < 16) : (a.k < 32))) || a.k > 2048) {',
    '        return false;',
    '    }',
])
new2 = NL.join([
    '    if (!kAny) {',
    '        if (a.n < 4096) { return false; }',
    '        if (a.m > 131072) { return false; }',
    '        if (kW) {',
    '            if (!((DD == 2) && !FP16 && a.k >= 9 && a.k <= 31 && a.n >= 4096 && a.n <= 8192)) { return false; }',
    '        } else if (((((DD == 2) && FP16) ? (a.k < 16) : (a.k < 32))) || a.k > 2048) {',
    '            return false;',
    '        }',
    '    }',
])
if t.count(old2) != 1:
    raise SystemExit('B hit %d' % t.count(old2))
t = t.replace(old2, new2)
io.open(P, 'w', encoding='utf-8', newline=NL).write(t)
print('gate fixed bytes=%d' % len(t.encode('utf-8')))