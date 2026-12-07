# -*- coding: utf-8 -*-
"""build/v2135_prefire.py —— **v2135-us4-lowb-novs 专用**的发炮前静态自检（只读，不改任何文件）。

为什么另建：`build/_prefire_check.py` 是 **v2118 那一炮专用**的（父包硬编码 `v2116-t29-combo`、
A6/A7 锚点是 v2118 的 `hPl` / 探针号），拿它验 v2135 会**恒 FAIL 11 条**（缺文件/找不到锚点），
那不是本包的问题。本脚本按同一套 A1–A8 口径重写，只把「血统 / 锚点」换成 v2135 的。

用法： python -X utf8 -B build/v2135_prefire.py [--parent=<包名>] [<包名>]
       默认 包 = v2135-us4-lowb-novs，父包 = v2125-us4-c8unlock-div32

检查项（err 一条即 FAIL；目标 err=0 warn=0）：
  A1  4 个提交文件都在、总字节 < 390 000
  A2  4 文件 + NOTES.md **LF-only**（CRLF == 0、裸 CR == 0）
  A3  AICore 禁项 7 类 + `(float)(<无符号表达式>)` 回查
  A4  `workspace_bytes` 严格 = 0（`GetWorkspaceSizes(1)[0] = 0`，且无其它写入）
  A5  父包 4 文件 md5 对账；本包 host / 两个 tiling 头**与父包逐字节相同**；
      内核差异**逐块列出**且每一块都必须落在已文档化的唯一变量里
  A6  唯一变量锚点：内置固定模式形态在位、`greps` 恒等式、毒尾在两条 `GatherMask` **之后**、D=3 的 3×`Gather` 未动
  A7  没有引入新的 `RadiusProbeHook` 探针号
  A8  NOTES.md 三要素（血统 md5 / 预登记判据 / `[UNVERIFIED]`）
"""
import difflib
import hashlib
import io
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARGS = [a for a in sys.argv[1:] if not a.startswith('--parent=')]
PARENT_ARG = [a.split('=', 1)[1] for a in sys.argv[1:] if a.startswith('--parent=')]
PKG = ARGS[0] if ARGS else 'v2135-us4-lowb-novs'
PARENT = PARENT_ARG[0] if PARENT_ARG else 'v2125-us4-c8unlock-div32'

PKGDIR = os.path.join(ROOT, 'ops', 'radius', PKG)
PARDIR = os.path.join(ROOT, 'ops', 'radius', PARENT)

FILES = ['op_host/radius.cpp', 'op_kernel/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']
# 父包（v2125）四文件 md5：核过就没变过；任何一条变了说明冻结区被人动过
PARENT_MD5 = {
    'op_host/radius.cpp': '3a9117f4cbec71b55c9dc38203abcd38',
    'op_kernel/radius.cpp': '6489d70d9c40d9ddd39c5e8e82b34ca3',
    'op_kernel/radius_tiling.h': '1036a15004028cf2b3069319c56a7618',
    'op_kernel/tiling_key_radius.h': 'afada4ae46bf3485043760dd0bd40bde',
}
# 与父包**必须逐字节相同**的三个文件（唯一变量只在内核的 DD==2 解交错里）
MUST_EQUAL = ['op_host/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']

# A5c：内核差异只允许落在这些 token 附近（唯一变量的三处）
VAR_TOKENS = ('pmsk', 'GatherMask', 'greps', '0x55555555', '0xAAAAAAAA',
              'gsel0', 'gsel1', 'nwtot', 'v2135', '内置固定模式', 'uint8_t')

ERRS = []
WARNS = []


def err(tag, msg):
    ERRS.append('[%s] %s' % (tag, msg))


def warn(tag, msg):
    WARNS.append('[%s] %s' % (tag, msg))


def rb(rel, base=None):
    with open(os.path.join(base or PKGDIR, rel), 'rb') as f:
        return f.read()


def rt(rel, base=None):
    return rb(rel, base).decode('utf-8')


def md5(b):
    return hashlib.md5(b).hexdigest()


def strip_comments(t):
    t = re.sub(r'/\*.*?\*/', '', t, flags=re.S)
    t = re.sub(r'//[^\n]*', '', t)
    return t


def a1():
    tot = 0
    for rel in FILES:
        p = os.path.join(PKGDIR, rel)
        if not os.path.exists(p):
            err('A1', '缺文件 %s' % rel)
            continue
        tot += os.path.getsize(p)
    if tot >= 390000:
        err('A1', '4 文件合计 %d B ≥ 390 000（编译超时红线）' % tot)
    print('A1  4 文件合计 %d B（上限 390000）' % tot)


def a2():
    files = FILES + ['NOTES.md']
    bad = []
    for rel in files:
        p = os.path.join(PKGDIR, rel)
        if not os.path.exists(p):
            continue
        b = open(p, 'rb').read()
        ncrlf, ncr = b.count(b'\r\n'), b.count(b'\r')
        if ncrlf or ncr:
            bad.append('%s CRLF=%d 裸CR=%d' % (rel, ncrlf, ncr - ncrlf))
    if bad:
        err('A2', '; '.join(bad))
    print('A2  LF-only（4 文件 + NOTES.md）检查完成%s' % ('' if not bad else '  ← 有 CR'))


def a3():
    kt = strip_comments(rt('op_kernel/radius.cpp'))
    rules = [
        ('Muls<int32_t>', r'Muls\s*<\s*int32_t'),
        ('Duplicate<int64_t>', r'Duplicate\s*<\s*int64_t'),
        ('Select(', r'\bSelect\s*\('),
        ('RoundMode::CAST_FLOOR', r'CAST_FLOOR'),
        ('PRINTF', r'\bPRINTF'),
        ('getenv', r'\bgetenv'),
    ]
    for tag, pat in rules:
        m = re.search(pat, kt)
        if m:
            err('A3', '%s 出现：%s' % (tag, kt[max(0, m.start() - 50):m.end() + 30].replace('\n', ' ')))
    # `(float)(<无符号表达式>)`：本仓最贵的一条真机编译错误（AGENTS.md §4 第 7 条）。
    # 判法（启发式）：先把全文里声明成无符号的名字收集起来，只看**首操作数**是那种名字、或是 `(uint…)` 强转。
    #   ⚠️ 反例（必须不误报）：`(float)(slot + 1)` —— `slot` 是 `const int64_t`（L209/L577/L718），合法。
    uns = set(re.findall(r'\b(?:const\s+)?(?:uint8_t|uint16_t|uint32_t|uint64_t|size_t|unsigned(?:\s+\w+)?)'
                         r'\s+([A-Za-z_]\w*)', kt))
    hits = []
    for m in re.finditer(r'\(\s*float\s*\)\s*\(\s*', kt):
        seg = kt[m.end():m.end() + 160]
        mo = re.match(r'(?:\(\s*(?:uint8_t|uint16_t|uint32_t|uint64_t|unsigned|size_t)\s*\)'
                      r'|([A-Za-z_]\w*))', seg)
        if not mo:
            continue
        if mo.group(1) is None or mo.group(1) in uns:
            hits.append(kt[max(0, m.start() - 40):m.end() + 80].replace('\n', ' '))
    if hits:
        for h in hits[:4]:
            err('A3', '(float)(<无符号>) 命中（判题机会 `cast between floating and unsigned ... not allowed`）：%s' % h)
    print('A3  禁项扫描完成（7 类 + 无符号回查，无符号名 %d 个，命中 %d 条）' % (len(uns), len(hits)))


def a4():
    ht = strip_comments(rt('op_host/radius.cpp'))
    if 'GetWorkspaceSizes(1)' not in ht:
        err('A4', 'host 里找不到 `GetWorkspaceSizes(1)`')
    if not re.search(r'currentWorkspace\s*\[\s*0\s*\]\s*=\s*0\s*;', ht):
        err('A4', 'host 里找不到 `currentWorkspace[0] = 0;`')
    for m in re.finditer(r'currentWorkspace\s*\[\s*0\s*\]\s*=\s*([^;]+);', ht):
        if m.group(1).strip() != '0':
            err('A4', 'currentWorkspace[0] 被写成非 0：%s' % m.group(1).strip())
    print('A4  workspace = 0 确认（`size_t *ws = context->GetWorkspaceSizes(1); ws[0] = 0;`）')


def a5():
    for rel in FILES:
        p = os.path.join(PARDIR, rel)
        got = md5(open(p, 'rb').read())
        if got != PARENT_MD5[rel]:
            err('A5', '父包 %s md5 变了：%s（应为 %s）' % (rel, got, PARENT_MD5[rel]))
    for rel in MUST_EQUAL:
        if rb(rel) != rb(rel, PARDIR):
            err('A5', '%s 与父包**不**逐字节相同（本包唯一变量不该动它）' % rel)
    # 内核：逐块列出差异，每一块都必须落在唯一变量里
    a = strip_comments(rt('op_kernel/radius.cpp')).split('\n')
    b = strip_comments(rt('op_kernel/radius.cpp', PARDIR)).split('\n')
    sm = difflib.SequenceMatcher(None, b, a, autojunk=False)
    blocks = [op for op in sm.get_opcodes() if op[0] != 'equal']
    print('A5  父包 md5 全部未变；host/tiling/tiling_key 与父包逐字节相同；内核代码差异 %d 块' % len(blocks))
    for tag, i1, i2, j1, j2 in blocks:
        ctx = ' '.join(b[i1:i2] + a[j1:j2]).strip()
        if len(blocks) > 6:
            break
        ok = any(tok in ctx for tok in VAR_TOKENS)
        print('     [%s] 父 %d-%d → 本 %d-%d : %s' % (tag, i1 + 1, i2, j1 + 1, j2, ctx[:110]))
        if not ok:
            err('A5', '内核差异块不含唯一变量 token（父 %d-%d）：%s' % (i1 + 1, i2, ctx[:120]))
    if len(blocks) > 6:
        err('A5', '内核代码差异 %d 块 > 6，唯一变量被污染' % len(blocks))


def a6():
    kt = rt('op_kernel/radius.cpp')
    ktc = strip_comments(kt)
    i0 = ktc.find('bool RadiusSmallDirect')
    if i0 < 0:
        err('A6', '找不到 `bool RadiusSmallDirect`')
        return
    k = ktc.find('{', i0)
    d = 0
    while k < len(ktc):
        if ktc[k] == '{':
            d += 1
        elif ktc[k] == '}':
            d -= 1
            if d == 0:
                break
        k += 1
    body = ktc[i0:k + 1]
    ck = []
    ck.append(('内置固定模式在位（`(uint8_t)1` / `(uint8_t)2`）',
               'GatherMask(c0, raw, (uint8_t)1, false, 0u,' in body
               and 'GatherMask(c1, raw, (uint8_t)2, false, 0u,' in body))
    ck.append(('`greps = (al * 2u) / 64u`', 'const uint8_t greps = (uint8_t)((al * 2u) / 64u);' in body))
    ck.append(('`src0RepeatStride = 8`（= 256 B，与 Normal 模式每 repeat 吃 256 B 相容）',
               body.count('{1, greps, 8, 0}') == 2))
    ck.append(('用户掩码表已消失（无 `0x55555555`/`0xAAAAAAAA`）',
               '0x55555555' not in body and '0xAAAAAAAA' not in body))
    ck.append(('`pmsk` 只剩声明', body.count('pmsk') == 1))
    ck.append(('D=3 仍是 3×`Gather`（v1460 已判负，禁碰）', body.count('Gather(') == 3))
    ck.append(('压实仍是掩码模式（`true, nvu`）', 'true, nvu,' in body))
    # 毒尾顺序：两条 GatherMask 之后
    p1 = body.find('GatherMask(c1, raw, (uint8_t)2')
    p2 = body.find('nvu', p1) if p1 > 0 else -1
    pz = body.find('Duplicate(', p1) if p1 > 0 else -1
    ck.append(('毒尾在两条 `GatherMask` **之后**', p1 > 0 and pz > p1))
    for nm, ok in ck:
        if not ok:
            err('A6', nm)
    print('A6  唯一变量锚点 %d/%d 通过（%s）' % (sum(1 for _, o in ck if o), len(ck),
                                              '毒尾 attr 位置 %d/%d' % (p1, pz)))


def a7():
    kt = rt('op_kernel/radius.cpp')
    kp = rt('op_kernel/radius.cpp', PARDIR)
    mine = set(int(x) for x in re.findall(r'RadiusProbeHook\s*\(\s*(\d+)', kt))
    theirs = set(int(x) for x in re.findall(r'RadiusProbeHook\s*\(\s*(\d+)', kp))
    new = sorted(mine - theirs)
    if new:
        err('A7', '本包引入了新探针号 %s（判题包里不许留插桩）' % new)
    print('A7  探针号 新=%s 旧=%d 个' % (new, len(theirs)))


def a8():
    p = os.path.join(PKGDIR, 'NOTES.md')
    if not os.path.exists(p):
        err('A8', '缺 NOTES.md')
        return
    t = rt('NOTES.md')
    need = [('血统 md5', PARENT_MD5['op_kernel/radius.cpp'] in t),
            ('预登记判据', ('预登记' in t) or ('反证条件' in t)),
            ('[UNVERIFIED]', '[UNVERIFIED]' in t),
            ('sid', ('sid = 未发' in t) or ('sid = **未发**' in t))]
    for nm, ok in need:
        if not ok:
            err('A8', 'NOTES.md 缺「%s」' % nm)
    print('A8  NOTES.md 三要素 + sid 检查完成（%d 字符）' % len(t))


def main():
    print('== v2135 发炮前静态自检 ==  包=%s  父包=%s' % (PKG, PARENT))
    a1()
    a2()
    a3()
    a4()
    a5()
    a6()
    a7()
    a8()
    print('')
    for w in WARNS:
        print('  WARN %s' % w)
    for e in ERRS:
        print('  ERR  %s' % e)
    print('RESULT: %s  (err=%d warn=%d)' % ('PREFLIGHT OK' if not ERRS else 'PREFLIGHT FAIL',
                                            len(ERRS), len(WARNS)))
    return 0 if not ERRS else 1


if __name__ == '__main__':
    sys.exit(main())
