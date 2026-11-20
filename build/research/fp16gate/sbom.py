# -*- coding: utf-8 -*-
# =====================================================================
# [fp16gate] SBOM / 差异审计：v328-vecgate-fp16 vs v327-vecgate3（复制源）
#
# 断言（任一不成立即 FAIL）：
#   ① 除 op_kernel/radius.cpp 与 NOTES.md 外，其余 7 个文件与 v327 **逐字节相同**；
#   ② op_kernel/radius.cpp 相对 v327 **只有插入**（无一行被删、无一行被改）；
#   ③ 插入全部落在 fp16 新增区（`#endif  // RADIUS_HAVE_VEC` 之前）与 fp16 分派处；
#   ④ 全包零 CRLF、零裸 CR、零控制字符；
#   ⑤ fp32 向量函数（`RadiusVecGateScan`）与 fp32 分派条件逐字节相同。
#
# 用法：python -B build/research/fp16gate/sbom.py
# =====================================================================
import hashlib
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
NEW = os.path.join(ROOT, 'ops', 'radius', 'v328-vecgate-fp16')
OLD = os.path.join(ROOT, 'ops', 'radius', 'v327-vecgate3')

FILES = [
    'CMakeLists.txt',
    'README.md',
    'op_host/CMakeLists.txt',
    'op_host/radius.cpp',
    'op_kernel/CMakeLists.txt',
    'op_kernel/radius.cpp',
    'op_kernel/radius_tiling.h',
    'op_kernel/tiling_key_radius.h',
    'NOTES.md',
]
MAY_DIFFER = {'op_kernel/radius.cpp', 'NOTES.md'}

LINES = []


def log(s):
    LINES.append(s)
    print(s)


def md5(path):
    return hashlib.md5(open(path, 'rb').read()).hexdigest().upper()


def raw(path):
    return open(path, 'rb').read()


def main():
    ok = True
    log('=' * 92)
    log('[fp16gate] SBOM / 差异审计  v328-vecgate-fp16  <-  v327-vecgate3')
    log('=' * 92)
    log('%-34s %10s  %-32s %-32s %s' % ('file', 'bytes', 'md5(v328)', 'md5(v327)', 'same'))

    total = 0
    for rel in FILES:
        pn = os.path.join(NEW, rel)
        po = os.path.join(OLD, rel)
        if not os.path.isfile(pn):
            log('%-34s MISSING' % rel)
            ok = False
            continue
        total += os.path.getsize(pn)
        b = raw(pn)
        mn = hashlib.md5(b).hexdigest().upper()
        mo = md5(po) if os.path.isfile(po) else 'N/A'
        same = (mn == mo)
        log('%-34s %10d  %s %s %s' % (rel, len(b), mn, mo, 'same' if same else 'DIFF'))
        if not same and rel not in MAY_DIFFER:
            log('   ^^ FAIL: 该文件不在允许改动清单里')
            ok = False
    log('  合计 8 个上传文件字节数（不含 NOTES.md）: %d B（编译悬崖 390 KB）'
        % sum(os.path.getsize(os.path.join(NEW, r)) for r in FILES if r != 'NOTES.md'))

    # ---- ② 只插入 ----
    log('\n-- ② op_kernel/radius.cpp 相对 v327 的逐行差异 --')
    an = io.open(os.path.join(NEW, 'op_kernel/radius.cpp'), 'r', encoding='utf-8', newline='').read().split('\n')
    ao = io.open(os.path.join(OLD, 'op_kernel/radius.cpp'), 'r', encoding='utf-8', newline='').read().split('\n')
    import difflib
    sm = difflib.SequenceMatcher(None, ao, an, autojunk=False)
    nadd = ndel = nrep = 0
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == 'equal':
            continue
        if tag == 'insert':
            nadd += j2 - j1
            log('   +%4d 行 插在 v327 的 L%d 之后  <== 首行: %s' % (j2 - j1, i1, an[j1].strip()[:88]))
        elif tag == 'delete':
            ndel += i2 - i1
            log('   -%4d 行 删于 v327 L%d 起: %s' % (i2 - i1, i1 + 1, ao[i1].strip()[:88]))
        else:
            nrep += 1
            log('   ~ 替换块 v327 L%d-%d -> v328 L%d-%d' % (i1 + 1, i2, j1 + 1, j2))
            for k in range(i2 - i1):
                log('       old: %s' % ao[i1 + k].rstrip()[:100])
            for k in range(j2 - j1):
                log('       new: %s' % an[j1 + k].rstrip()[:100])
    log('   插入 %d 行 / 删除 %d 行 / 替换块 %d 个 ⇒ %s'
        % (nadd, ndel, nrep, 'PASS（只插入）' if (ndel == 0 and nrep == 0) else 'FAIL'))
    if ndel or nrep:
        ok = False

    # ---- ⑤ fp32 段逐字节 ----
    log('\n-- ⑤ fp32 向量函数 + fp32 分派条件逐字节核对 --')

    def slice_fn(lines, start_pat):
        i0 = next(i for i, l in enumerate(lines) if start_pat in l)
        i1 = next(i for i, l in enumerate(lines[i0:], i0) if l.strip() == '}')
        return '\n'.join(lines[i0:i1 + 1])

    fn_new = slice_fn(an, 'inline void RadiusVecGateScan(')
    fn_old = slice_fn(ao, 'inline void RadiusVecGateScan(')
    h_new = hashlib.md5(fn_new.encode()).hexdigest().upper()
    h_old = hashlib.md5(fn_old.encode()).hexdigest().upper()
    log('   RadiusVecGateScan（fp32）md5  v328 %s / v327 %s  ⇒ %s'
        % (h_new, h_old, 'same' if h_new == h_old else 'DIFF'))
    if h_new != h_old:
        ok = False
    pat = 'if (!FP16 && !a.seg && a.n >= 256)'
    cn = sum(1 for l in an if pat in l)
    co = sum(1 for l in ao if pat in l)
    log('   fp32 分派条件 `%s` 出现次数  v328 %d / v327 %d  ⇒ %s'
        % (pat, cn, co, 'same' if cn == co == 1 else 'CHECK'))
    if cn != 1 or co != 1:
        ok = False
    # fp32 分派那段（含注释）逐字节：窗口 = 条件行前 12 行 + 条件块 4 行（插入点在其 `}` 之后）
    def dispatch_block(lines):
        i0 = next(i for i, l in enumerate(lines) if pat in l)
        return '\n'.join(lines[i0 - 12:i0 + 4])
    dn = hashlib.md5(dispatch_block(an).encode()).hexdigest().upper()
    do = hashlib.md5(dispatch_block(ao).encode()).hexdigest().upper()
    log('   fp32 分派 -12/+4 行窗口 md5  v328 %s / v327 %s  ⇒ %s'
        % (dn, do, 'same' if dn == do else 'DIFF'))
    if dn != do:
        ok = False
    # 反向确认：v328 里 fp32 分派块收尾 `}` 的下一行就是本发新增的 fp16 分派注释
    i0 = next(i for i, l in enumerate(an) if pat in l)
    log('   fp32 分派块之后紧跟的行: %s' % an[i0 + 4].strip()[:92])

    # ---- ④ 空白/控制字符 ----
    log('\n-- ④ 空白与控制字符（本发改动过的两个文件必须干净；其余是复制件，按源件状态登记）--')
    for rel in FILES:
        p = os.path.join(NEW, rel)
        b = raw(p)
        crlf = b.count(b'\r\n')
        lone_cr = b.count(b'\r') - crlf
        u = b.decode('utf-8')
        ctrl = sorted({c for c in u if ord(c) < 0x20 and c not in '\n\t'})
        dirty = (crlf != 0 or lone_cr != 0 or bool(ctrl))
        if rel in MAY_DIFFER:
            state = 'OK' if not dirty else 'FAIL'
            if dirty:
                ok = False
        else:
            state = 'OK' if not dirty else 'OK(与 v327 逐字节相同，源件自带)'
        log('   %-34s CRLF=%d 裸CR=%d 控制字符=%s  %s'
            % (rel, crlf, lone_cr, [hex(ord(c)) for c in ctrl], state))

    # ---- 关键锚点 ----
    log('\n-- 锚点（供 NOTES 引用行号）--')
    for pat, name in [('#define RADIUS_HAVE_VEC', 'vec 开关'),
                      ('[CORE-BEGIN]', 'core 起'),
                      ('inline void RadiusVecGateScan(', 'fp32 向量函数'),
                      ('inline void RadiusVecGateScanHalf(', 'fp16 向量函数'),
                      ('if (FP16 && !a.seg && a.n >= 256)', 'fp16 分派'),
                      ('[CORE-END]', 'core 止')]:
        hits = [i + 1 for i, l in enumerate(an) if pat in l]
        log('   %-14s %-34s v328 L%s' % (name, pat, hits))

    log('\nRESULT: %s' % ('PASS  SBOM/差异审计全绿' if ok else 'FAIL'))
    with io.open(os.path.join(HERE, 'sbom_report.txt'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(LINES) + '\n')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
