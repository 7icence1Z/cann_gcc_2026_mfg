# -*- coding: utf-8 -*-
"""给 build/v2158_verify.py 加一道「32 B 对齐硬断言」（真机 507035 防线）。

插两处：
  ① `def align_audit(adds, kern)` 函数（逐条列出本包**新增**的每个向量写调用点 + 对齐证明；
     未在允许表里的 = 不合格；segA 那四条必须物理落在 `if (alOK) {` 与 `} else {` 之间）；
  ② `static_gate()` 里调用它，把问题并进 `bad`。
"""
import io
import os
import sys

P = os.path.join("build", "v2158_verify.py")
raw = io.open(P, "rb").read()
assert b"\r" not in raw
s = raw.decode("utf-8")

FUNC = u'''
# ---------------------------------------------------------------------------
# 32 B 对齐硬断言（AGENTS §4.1：向量写按 32 B 粒度落盘，基址/长度非 8 的倍数 ⇒
# 真机 `ACL error 507035`，而本地 shim **不查对齐** ⇒ 会 100% 全绿。上届为此炸了 4 次。）
#
# 本包**新增**的每一个向量写调用点都必须在这张允许表里，并写明它的对齐来源。
# 三种来源：
#   STRUCT : 下标是 `kk8` / `as`(=ceil256) / 0 / 32 这类**结构常量**的倍数 ⇒ 恒 8 的倍数；
#   ENDONLY: 起点对齐、长度是任意值 ⇒ 只有**端部**溢出（与父包同形态，父包在真机 8/8 Pass 跑着）；
#   GATED  : 下标是数据相关的任意整数 ⇒ 必须物理落在 `if (alOK) {` ... `} else {` 之间。
# ---------------------------------------------------------------------------
ALIGN_OK = {
    'Duplicate(qvi, (int32_t)qs0, (uint32_t)kk8);':
        ('STRUCT', 'dst = qvi 基址(oIX+4096) + 0；len = kk8 = ceil8(kk)'),
    'Adds(qvi[(uint32_t)(m2 * kk8)], qvi, (int32_t)m2, (int32_t)(cnt2 * kk8));':
        ('STRUCT', 'dst off = m2*kk8；len = cnt2*kk8'),
    'Duplicate(mkpi, (int32_t)(lastbl * 0x01010101u), 32u);':
        ('STRUCT', 'dst = mkpi 基址 + 0；len = 32'),
    'Duplicate(mkpi, (int32_t)((0xFFu | (lastbl << 8u)) * 0x00010001u), 32u);':
        ('STRUCT', '同上'),
    'Duplicate(mkpi, (int32_t)(0xFFFFFFu | (lastbl << 24u)), 32u);':
        ('STRUCT', '同上'),
    'Duplicate(mkpi, (int32_t)-1, 32u);':
        ('STRUCT', '同上'),
    'Duplicate(tmpi, (int32_t)-1, (uint32_t)(rem * kk8i));':
        ('STRUCT', 'dst = tmpi 基址 + 0；len = rem*kk8i'),
    'GatherMask(tmpi[(uint32_t)(t * kk8i)], ixi32, mk8U[mOff], true, nvu, {1, 1, 0, 0}, selv);':
        ('ENDONLY', 'dst off = t*kk8i（8 的倍数）；count=nvu 任意 ⇒ 仅端部溢出，与父包同形态'),
    'Adds(o1i[(uint32_t)(q0 * kk8)], tmpi, (int32_t)0, (int32_t)(rem * kk8i));':
        ('STRUCT', 'dst off = q0*kk8；len = rem*kk8i'),
    'Adds(o1i[rowOff], d2i[base], (int32_t)0, (int32_t)ch);':
        ('GATED', 'rowOff/base 结构对齐；ch 由 alOK 闸'),
    'Adds(o1i[rowOff + (uint32_t)ch], d2i[base + (uint32_t)s0], (int32_t)0, (int32_t)nb);':
        ('GATED', 'rowOff+ch / base+s0；ch、s0、nb 由 alOK 闸'),
    'Adds(o1i[rowOff + (uint32_t)(ch + nb)], d2i[base], (int32_t)0, (int32_t)nc);':
        ('GATED', 'rowOff+ch+nb / base；ch、nb、nc 由 alOK 闸'),
    'Duplicate(o1i[rowOff + (uint32_t)tot2], (int32_t)-1, (uint32_t)(kk8 - tot2));':
        ('GATED', 'rowOff+tot2；tot2 = ch+nb+nc 由 alOK 闸'),
}
VW = ('Adds(', 'Duplicate(', 'GatherMask(', 'DataCopyPad(', 'DataCopy(')


def align_audit(adds, kern):
    """① 新增向量写调用点逐个对齐取证；② segA 四条必须真在 `if (alOK)` 分支里。"""
    probs = []
    n = 0
    for l in adds:
        t = l.strip()
        if t.startswith('//') or t.startswith('*') or t.startswith('/*'):
            continue                       # 注释里的调用点不算
        if not any(v in t for v in VW):
            continue
        n += 1
        rec = ALIGN_OK.get(t)
        if rec is None:
            probs.append('新增向量写调用点未取证（32 B 对齐不许靠猜）: %s' % t[:110])
        else:
            print('  [align] %-8s %s' % (rec[0], t[:96]))
    print('  新增向量写调用点 %d 个，允许表 %d 条' % (n, len(ALIGN_OK)))
    # ---- ② 闸门物理位置：segA 四条必须在 `if (alOK) {` 之后、对应 `} else {` 之前 ----
    try:
        iA = kern.index('if (alOK) {')
        iB = kern.index('} else {', iA)
    except ValueError:
        probs.append('找不到 `if (alOK) {` / `} else {` 闸门')
        return probs
    gated = [t for t, (kind, _) in ALIGN_OK.items() if kind == 'GATED']
    for t in gated:
        p = kern.find(t)
        if p < 0:
            probs.append('GATED 调用点不在内核里: %s' % t[:80])
        elif not (iA < p < iB):
            probs.append('GATED 调用点没落在 alOK 分支内: %s' % t[:80])
    body = kern[iB:kern.index('\\n    }\\n', iB)]
    for v in VW:
        if v in body:
            probs.append('`} else {` 兜底分支里出现向量写 `%s`（必须是纯标量）' % v)
    print('  对齐闸门: alOK 分支内 GATED 调用点 %d/%d，兜底分支无向量写' % (
        sum(1 for t in gated if iA < kern.find(t) < iB), len(gated)))
    for p in probs:
        print('  !! %s' % p)
    return probs

'''

anchor = u"def main():"
assert s.count(anchor) == 1
s = s.replace(anchor, FUNC.lstrip(u"\n") + u"\n" + anchor)

old = u"    for b in bad:\n        print('  !! %s' % b)\n    print('  静态红线: %s'"
assert s.count(old) == 1
new = (u"    bad += align_audit(adds, io.open(os.path.join(PKG_NEW, 'op_kernel/radius.cpp'),\n"
       u"                                      encoding='utf-8').read())\n"
       u"    for b in bad:\n        print('  !! %s' % b)\n    print('  静态红线: %s'")
s = s.replace(old, new)

assert b"\r" not in s.encode("utf-8")
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("patched v2158_verify.py, bytes =", os.path.getsize(P))
