# -*- coding: utf-8 -*-
"""v2127 kernel patch: (1) drop the kScal scalar-writeback arm, (2) route both staged
batch writes through RADIUS_TAILPAD (blockLen % 32 == 0 rule, FACTS 12.26 rule 1).

Every edit is asserted: the script fails loudly if an anchor is missing or if the
structural balance is off. Writes back with newline='' so the file stays LF-only.
"""
import io
import sys

P = 'ops/radius/v2127-c6-csr-direct/op_kernel/radius.cpp'
src = io.open(P, encoding='utf-8', newline='').read()
orig_bytes = len(src.encode('utf-8'))
L = src.split('\n')
log = []


def find_one(sub, start=0):
    """index of the single line containing `sub` (must be unique in the file)."""
    hits = [i for i in range(len(L)) if sub in L[i]]
    if len(hits) != 1:
        sys.exit('ANCHOR %r -> %d hits (lines %s)' % (sub, len(hits), [h + 1 for h in hits]))
    return hits[0]


def find_multi(sub):
    hits = [i for i in range(len(L)) if sub in L[i]]
    if not hits:
        sys.exit('ANCHOR %r -> 0 hits' % (sub,))
    return hits


# ---------------- 1. kScal declaration -> comment ----------------
i = find_one('bool kScal = false;')
ind = L[i][:len(L[i]) - len(L[i].lstrip())]
L[i] = ind + '// [v2127] kScal 标量写回态已删除：垫存区装不下就 `return false`（退回 `RadiusUbDirect`）。'
log.append('decl L%d' % (i + 1))

# ---------------- 2. qInO0 comment: drop the "!kScal" clause ----------------
i = find_one('int32_t qInO0 = (DD == 2) ? 4 : 5;')
ind = L[i][:len(L[i]) - len(L[i].lstrip())]
L[i] = (ind + 'int32_t qInO0 = (DD == 2) ? 4 : 5;   // [v2121 C6-2] o0 中放置的查询平面数'
        + '（仅 `kW` 档可拆分到 o1；`!kScal` 条件随 kScal 态一并删除）')
log.append('qInO0 L%d' % (i + 1))

# ---------------- 3. stOff: kScal never true any more ----------------
i = find_one('const uint64_t stOff = o; if (!kScal) { o += stB; }')
ind = L[i][:len(L[i]) - len(L[i].lstrip())]
L[i] = (ind + 'const uint64_t stOff = o; o += stB;   // [v2127] kScal 已删 ⇒ 垫存区恒占位'
        + '（`!kW` 时 stB=0，等价旧式）')
log.append('stOff L%d' % (i + 1))

# ---------------- 4. remove the six `if (kW && kScal) { ... } else if (kW) {` arms ----------------
guards = find_multi('if (kW && kScal) {')
removed = 0
for i in reversed(guards):
    ind = L[i][:len(L[i]) - len(L[i].lstrip())]
    j = None
    for k in range(i + 1, min(i + 12, len(L))):
        if L[k].strip() == '} else if (kW) {':
            j = k
            break
    if j is None:
        sys.exit('no "} else if (kW) {" within 12 lines after L%d' % (i + 1))
    body = L[i + 1:j]
    if not all(any(t in b for t in ('RADIUS_ROWSCAL', '//', '{', '}', 'for (')) for b in body):
        sys.exit('unexpected arm body at L%d: %r' % (i + 1, body))
    code = [b for b in body if b.strip() and not b.lstrip().startswith('//')]
    if not code:
        pass                       # arm body is comment-only (the "already written in S5" note)
    elif not any('RADIUS_ROWSCAL' in b for b in code):
        sys.exit('arm at L%d has code but no RADIUS_ROWSCAL (refusing): %r' % (i + 1, code))
    removed += (j - i)
    L[i:j + 1] = [ind + 'if (kW) {']
    log.append('arm L%d..%d -> if (kW) {' % (i + 1, j + 1))

# ---------------- 5. the two staged batch writes -> RADIUS_TAILPAD ----------------
for gt, gp in (('gO1', 'a.o1'), ('gO0', 'a.o0')):
    head = 'DataCopyPad(%s[(uint32_t)((q0 + tb) * kk)], u.row64(),' % gt
    cands = [i for i in range(len(L) - 1)
             if head in L[i] and '{1u, (uint32_t)(nb * (int32_t)kk * 8), 0u, 0u, 0u});' in L[i + 1]]
    if len(cands) != 1:
        sys.exit('ANCHOR %r -> %d kW-arm hits (lines %s)' % (head, len(cands), [c + 1 for c in cands]))
    i = cands[0]
    # the preceding line must be the RPAD for the same batch (probe kept by the macro itself)
    if 'RPAD((int64_t)(q0 + tb) * (int64_t)kk * 8' not in L[i - 1]:
        sys.exit('unexpected line before L%d: %r' % (i + 1, L[i - 1]))
    if '{1u, (uint32_t)(nb * (int32_t)kk * 8), 0u, 0u, 0u});' not in L[i + 1]:
        sys.exit('unexpected params at L%d: %r' % (i + 2, L[i + 1]))
    ind = L[i - 1][:len(L[i - 1]) - len(L[i - 1].lstrip())]
    L[i - 1:i + 2] = [
        ind + '// [v2127] 507015 修复点：`blockLen` 必须 32 B 整倍数（FACTS 12.26 规则 1）',
        ind + 'RADIUS_TAILPAD(%s, %s, (int64_t)(q0 + tb) * (int64_t)kk, u.row64(),'
              ' nb * (int32_t)kk);' % (gt, gp),
    ]
    log.append('tailpad %s L%d' % (gt, i + 1))

# ---------------- 6. scrub the remaining comment mentions ----------------
# 3 targeted comment rewrites first, so the blanket scrub below has nothing ugly left to do
for old, new in (
        (u'（仅 `kW` 档可拆分到 o1；`!kScal` 条件随 kScal 态一并删除）', u'（仅 `kW` 档可拆分到 o1）'),
        (u'（仅 DD==2 && kW && !kScal）', u'（仅 DD==2 && kW）'),
        (u'// [v2127] kScal 标量写回态已删除', u'// [v2127] 标量写回态已删除'),
        (u'// [v2127] kScal 已删 ⇒', u'// [v2127] 标量写回态已删 ⇒'),
):
    joined = '\n'.join(L)
    if old not in joined:
        sys.exit('comment anchor missing: %r' % (old,))
    L = joined.replace(old, new).split('\n')

leftover = []
for idx, line in enumerate(L):
    if 'kScal' in line.split('//')[0]:
        leftover.append((idx + 1, line.strip()))
if leftover:
    sys.exit('code still mentions kScal: %r' % (leftover,))
n_cmt = 0
for idx, line in enumerate(L):
    if 'kScal' in line:
        L[idx] = line.replace('kScal', '（旧标量写回态）')
        n_cmt += 1
log.append('comment scrub %d lines' % n_cmt)

out = '\n'.join(L)
if 'RADIUS_ROWSCAL' in out:
    sys.exit('RADIUS_ROWSCAL still present')
io.open(P, 'w', encoding='utf-8', newline='').write(out)
nb = len(out.encode('utf-8'))
print('patched %s: %d -> %d bytes (delta %+d)' % (P, orig_bytes, nb, nb - orig_bytes))
print('arms removed: %d source lines' % removed)
for r in log:
    print('  ' + r)
