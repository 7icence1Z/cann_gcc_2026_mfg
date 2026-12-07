# -*- coding: utf-8 -*-
# 把 v2028 的阶段 3 回退成 v2026 基线的逐字实现（Q2 两段式归约作废：pre 行是"每核私有"的量，
# 单个合并行只能容纳一个核的值 ⇒ 40 核读到同一个 pre ⇒ 池写冲突/空洞）。
import io, re, sys

NEW = r'ops\radius\v2028-csr-plana\op_kernel\radius.cpp'
OLD = r'ops\radius\v2026-grand-us4-csr\op_kernel\radius.cpp'

src = io.open(NEW, encoding='utf-8', newline='').read().split('\n')
base = io.open(OLD, encoding='utf-8', newline='').read().split('\n')
print('new lines %d, base lines %d' % (len(src), len(base)))


def find(lines, pat, start=0):
    for i in range(start, len(lines)):
        if pat in lines[i]:
            return i
    raise SystemExit('not found: %r' % pat)


# ---- 1) 删除 scOff / gSC ----
i = find(src, '[v2028 · Q2] 两段式归约的"合并行"scratch')
j = find(src, 'const uint64_t scOff = o; o += 4ull * (uint64_t)C * 4ull;')
assert j - i <= 6, (i, j)
del src[i:j + 1]
i = find(src, 'gSC.SetGlobalBuffer(')
del src[i]
i = find(src, 'GlobalTensor<float> gBB, gPH, gQH')
assert 'gSC' in src[i], src[i]
src[i] = src[i].replace(', gSC;', ';')
print('gSC decl ->', src[i])

# ---- 2) 阶段 3 整体换成基线实现 ----
a = find(src, '阶段 3：[v2028 · Q2]')
b = find(src, 'syncAll();                                    // #2b', a)
print('replace new[%d..%d]' % (a + 1, b + 1))
c = find(base, '阶段 3：读 40 行直方图（一次 8 行 DMA）')
d = find(base, 'syncAll();                                    // #2b', c)
print('with base[%d..%d]' % (c + 1, d + 1))
assert src[b].strip().startswith('syncAll();') and base[d].strip().startswith('syncAll();')
src[a:b + 1] = base[c:d + 1]

# ---- 3) 残留的 #2c / 8 道 SyncAll 字样 ----
txt = '\n'.join(src)
txt = txt.replace(' ⇒ 40 核一律 8 次 `SyncAll`', ' ⇒ 40 核一律 7 次 `SyncAll`')
out = txt.split('\n')
left = [(k + 1, l) for k, l in enumerate(out) if '#2c' in l or '第 8 道' in l or 'scOff' in l or 'gSC' in l]
print('leftover Q2 refs:', len(left))
for k, l in left[:10]:
    print('  %d: %s' % (k, l.strip()[:120]))

io.open(NEW, 'w', encoding='utf-8', newline='\n').write('\n'.join(out))
print('written, lines =', len(out))
