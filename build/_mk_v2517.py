import hashlib
import os
import shutil
import sys

sys.stdout.reconfigure(encoding='utf-8')

ROOT = r'D:\cann_gcc_2026_mfg'
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2474-t4tab')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2517-us4defma')

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST, ignore=shutil.ignore_patterns('.git', '__pycache__'))

KP = os.path.join(DST, 'op_kernel', 'radius.cpp')
raw = open(KP, 'rb').read().decode('utf-8')
t = raw.replace('\r\n', '\n')
lines = t.split('\n')

# 1) locate the FMA block: the comment line starting with "//   ===== [v2335-us4-fma"
# 命中两处：L1247 是本地门禁的 `MulAddDst` shim（FPGATE_LAND 闸内，真机不编译），
# L2635 才是真正的代码改动。只撤真机那一处，shim 留着（其余 bug 分支也不再用它，无害）。
i0 = [i for i, l in enumerate(lines) if 'v2335-us4-fma' in l and '唯一变量' in l]
assert len(i0) == 1, i0
start = i0[0]
# 2) the block ends at the closing brace of the `if (DD == 3) { ... }` that follows
j = start
while 'if (DD == 3) {' not in lines[j]:
    j += 1
    assert j < start + 40, 'DD==3 not found'
k = j
while lines[k].strip() != '}':
    k += 1
    assert k < j + 20, 'close brace not found'
end = k  # inclusive

print('replacing v2474 L%d..L%d (inclusive), %d lines' % (start + 1, end + 1, end - start + 1))
for i in range(start, end + 1):
    print('  %5d | %s' % (i + 1, lines[i][:130]))

NEW = [
    '        //   ===== [v2517-us4defma · 唯一变量] 撤掉 [v2335-us4-fma]，退回 `Mul + Add` 两次舍入 =====',
    '        //   依据（判题读数，两个独立发）：',
    '        //     带 FMA：c1 7.024 / 7.170 · c7 7.177 / 7.250 · c8 6.917 / 7.267',
    '        //     无 FMA：c1 6.890      · c7 7.057      · c8 6.817       （纪录提交 v2202-c5-cidfold）',
    '        //   ⇒ 三个 µs 格 × 两发 = 6/6 同向更慢。`MulAddDst` 在这颗核上不是免费的融合，',
    '        //     而且它顺带少掉的 2 道 `PipeBarrier<PIPE_V>` 也没换来时间。',
    '        //   负结果后来被并进了 t4tab 这条栈底，四天来一直在付这笔钱。',
    '        for (int32_t t = 0; t < rem; ++t) { Adds(d2[t * asw], c0, -yy0[t], al); }',
    '        PipeBarrier<PIPE_V>();',
    '        Mul(d2, d2, d2, (uint32_t)tl);',
    '        for (int32_t t = 0; t < rem; ++t) { Adds(tt[t * asw], c1, -yy1[t], al); }',
    '        PipeBarrier<PIPE_V>();',
    '        Mul(tt, tt, tt, (uint32_t)tl);',
    '        PipeBarrier<PIPE_V>();',
    '        Add(d2, d2, tt, (uint32_t)tl);',
    '        if (DD == 3) {',
    '            PipeBarrier<PIPE_V>();',
    '            for (int32_t t = 0; t < rem; ++t) { Adds(tt[t * asw], c2, -yy2[t], al); }',
    '            PipeBarrier<PIPE_V>();',
    '            Mul(tt, tt, tt, (uint32_t)tl);',
    '            PipeBarrier<PIPE_V>();',
    '            Add(d2, d2, tt, (uint32_t)tl);',
    '        }',
]

out = lines[:start] + NEW + lines[end + 1:]
txt = '\n'.join(out)
open(KP, 'wb').write(txt.encode('utf-8'))

b = open(KP, 'rb').read()
s = b.decode('utf-8')
crlf = s.count('\r\n')
cr = s.count('\r') - crlf
ctrl = [c for c in s if ord(c) < 0x20 and c not in '\n\t']
print('--- self-check ---')
print('bytes %d  lines %d' % (len(b), s.count('\n')))
print('crlf %d  bare-cr %d  ctrl %d  fffd %d' % (crlf, cr, len(ctrl), s.count('\ufffd')))
print('md5 %s' % hashlib.md5(b).hexdigest())
assert crlf == 0 and cr == 0 and len(ctrl) == 0 and s.count('\ufffd') == 0
assert 'MulAddDst(d' not in s, 'MulAddDst call still present'
print('MulAddDst call sites: 0 (L1247 的本地门禁 shim 定义保留，FPGATE_LAND 闸内、真机不编译)')
print('PipeBarrier<PIPE_V> count: %d' % s.count('PipeBarrier<PIPE_V>'))

print('--- new region ---')
for i in range(start - 2, start + len(NEW) + 2):
    print('%5d | %s' % (i + 1, out[i][:130]))

tot = sum(os.path.getsize(os.path.join(r_, f)) for r_, _, fs in os.walk(DST) for f in fs)
print('package total %d B' % tot)
