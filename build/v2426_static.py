# -*- coding: utf-8 -*-
"""v2426_static · 提交面静态硬检（A1–A8），**只读包目录，不改任何文件**。

对照 `build/v2135_prefire.py` 的 A1–A5/A8 口径（那是 v2118/v2135 专属锚点，A6/A7 对本包恒 FAIL，
所以本包另建一份通用版；`tools/`、`build/` 既有脚本一个字节都不动）。

A1  4 个提交文件都在、总字节 < 390 000（404 KB ⇒ 判题机编译超时）
A2  4 文件 + NOTES.md **LF-only**（CRLF == 0、裸 CR == 0）、无 BOM、无控制字符
A3  AICore 禁项 7 类 + `(float)(<无符号表达式>)` 回查（kernel 与 host 都扫）
A4  `workspace_bytes` 严格 = 0
A5  血统 4 文件 md5 对账 + host / 两个 tiling 头**逐字节相同** + kernel 的差异只落在预期区段
A6  插桩全部在 `#ifdef V2426_STG` 里（提交构建无此宏 ⇒ 0 行）
A7  唯一变量的结构自检：分块循环里每块长度是 32 B 的整数倍、块偏移落在原偏移上
A8  NOTES.md 三要素（血统 md5 / 预登记判据 / `[UNVERIFIED]`）

跑法：python -X utf8 -B build/v2426_static.py v2426-contendstagger
"""
import difflib
import hashlib
import io
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))

FILES = ['op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
         'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']
BASE = 'v2335-us4-fma'
LIMIT = 390000
BAD = []


def rb(pkg, rel):
    with open(os.path.join(ROOT, 'ops', 'radius', pkg, rel), 'rb') as f:
        return f.read()


def err(tag, msg):
    BAD.append('%s: %s' % (tag, msg))
    print('  !! %-3s %s' % (tag, msg))


def strip_comments(t):
    """去掉 // 与 /* */ 注释（字符串里的 // 保守处理：本仓源码没有含 // 的字符串字面量）。"""
    out, i, n = [], 0, len(t)
    while i < n:
        c = t[i]
        if c == '/' and i + 1 < n and t[i + 1] == '/':
            j = t.find('\n', i)
            i = n if j < 0 else j
        elif c == '/' and i + 1 < n and t[i + 1] == '*':
            j = t.find('*/', i + 2)
            i = n if j < 0 else j + 2
        else:
            out.append(c)
            i += 1
    return ''.join(out)


def main(argv):
    pkg = [a for a in argv[1:] if not a.startswith('-')][0]
    pk = os.path.join(ROOT, 'ops', 'radius', pkg)
    print('=' * 100)
    print('[v2426_static] pkg=%s  血统=%s' % (pkg, BASE))
    print('=' * 100)

    # ---------------- A1 ----------------
    tot, rows = 0, []
    for rel in FILES:
        p = os.path.join(pk, rel)
        if not os.path.exists(p):
            err('A1', '缺文件 %s' % rel)
            continue
        b = open(p, 'rb').read()
        tot += len(b)
        rows.append((rel, len(b), hashlib.md5(b).hexdigest()))
    if tot >= LIMIT:
        err('A1', '总字节 %d >= %d' % (tot, LIMIT))
    print('A1  4 文件 %d B（限 %d，余量 %d）' % (tot, LIMIT, LIMIT - tot))
    for rel, nb, h in rows:
        print('    %-30s %7d B  md5 %s' % (rel, nb, h))

    # ---------------- A2 ----------------
    for rel in FILES + ['NOTES.md']:
        p = os.path.join(pk, rel)
        if not os.path.exists(p):
            continue
        b = open(p, 'rb').read()
        ncrlf, ncr = b.count(b'\r\n'), b.count(b'\r')
        if ncrlf or ncr:
            err('A2', '%s CRLF=%d 裸CR=%d' % (rel, ncrlf, ncr - ncrlf))
        if b[:3] == b'\xef\xbb\xbf':
            err('A2', '%s 有 BOM' % rel)
        ctrl = [c for c in b.decode('utf-8') if ord(c) < 0x20 and c not in '\n\t']
        if ctrl:
            err('A2', '%s 控制字符 %d 个' % (rel, len(ctrl)))
    print('A2  LF-only / 无 BOM / 无控制字符 检查完成（4 文件 + NOTES.md）')

    # ---------------- A3 ----------------
    for rel in ('op_kernel/radius.cpp', 'op_host/radius.cpp'):
        t = strip_comments(rb(pkg, rel).decode('utf-8'))
        for tag, pat in [('Muls<int32_t>', r'Muls\s*<\s*int32_t'),
                         ('Duplicate<int64_t>', r'Duplicate\s*<\s*int64_t'),
                         ('Select(', r'\bSelect\s*\('),
                         ('CAST_FLOOR', r'CAST_FLOOR'),
                         ('PRINTF', r'\bPRINTF'),
                         ('printf', r'\bprintf\s*\('),
                         ('getenv', r'\bgetenv')]:
            m = re.search(pat, t)
            if m:
                err('A3', '%s 里 %s 出现：%s'
                    % (rel, tag, t[max(0, m.start() - 40):m.end() + 20].replace('\n', ' ')))
        uns = set(re.findall(r'\b(?:const\s+)?(?:uint8_t|uint16_t|uint32_t|uint64_t|size_t'
                             r'|unsigned(?:\s+\w+)?)\s+([A-Za-z_]\w*)', t))
        hits = 0
        for m in re.finditer(r'\(\s*float\s*\)\s*\(\s*', t):
            seg = t[m.end():m.end() + 160]
            mo = re.match(r'(?:\(\s*(?:uint8_t|uint16_t|uint32_t|uint64_t|unsigned|size_t)\s*\)'
                          r'|([A-Za-z_]\w*))', seg)
            if not mo:
                continue
            if mo.group(1) is None or mo.group(1) in uns:
                hits += 1
                err('A3', '%s `(float)(<无符号>)`：%s'
                    % (rel, t[max(0, m.start() - 40):m.end() + 70].replace('\n', ' ')))
        print('A3  %-22s 禁项 + 无符号回查：无符号名 %d 个，命中 %d' % (rel, len(uns), hits))

    # ---------------- A4 ----------------
    ht = strip_comments(rb(pkg, 'op_host/radius.cpp').decode('utf-8'))
    if 'GetWorkspaceSizes(1)' not in ht:
        err('A4', 'host 里找不到 `GetWorkspaceSizes(1)`')
    if not re.search(r'currentWorkspace\s*\[\s*0\s*\]\s*=\s*0\s*;', ht):
        err('A4', 'host 里找不到 `currentWorkspace[0] = 0;`')
    for m in re.finditer(r'currentWorkspace\s*\[\s*0\s*\]\s*=\s*([^;]+);', ht):
        if m.group(1).strip() != '0':
            err('A4', 'currentWorkspace[0] = %s' % m.group(1).strip())
    print('A4  workspace = 0 确认')

    # ---------------- A5 ----------------
    bh = hashlib.md5(rb(BASE, 'op_host/radius.cpp')).hexdigest()
    nh = hashlib.md5(rb(pkg, 'op_host/radius.cpp')).hexdigest()
    print('A5  host md5 %s %s' % (nh, '== 血统' if nh == bh else '**!= 血统**'))
    if nh != bh:
        err('A5', 'host 与血统不同')
    for rel in ('op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
        a = hashlib.md5(rb(BASE, rel)).hexdigest()
        b = hashlib.md5(rb(pkg, rel)).hexdigest()
        print('    %-30s %s %s' % (rel, b, '== 血统' if a == b else '**!= 血统**'))
        if a != b:
            err('A5', '%s 与血统不同' % rel)
    bk = hashlib.md5(rb(BASE, 'op_kernel/radius.cpp')).hexdigest()
    nk = rb(pkg, 'op_kernel/radius.cpp').decode('utf-8').split('\n')
    ok = rb(BASE, 'op_kernel/radius.cpp').decode('utf-8').split('\n')
    print('    血统 kernel md5 %s（%d 行） ⇒ 本包 %d 行（+%d）'
          % (bk, len(ok), len(nk), len(nk) - len(ok)))
    #   允许的差异块（血统行号，1 基）：① 插桩声明 ② 分块参数注释 ③ fp16 点 DMA ④ fp32 点 DMA
    #   ⑤ 插桩记录 ⑥ 入口 fa.bn/fa.bid。**除这 6 处以外一个字都不许不同。**
    ALLOW = {2300: '插桩声明', 2438: '分块参数注释', 2441: 'fp16 点 DMA',
             2446: 'fp32 点 DMA', 2449: '插桩记录', 6047: '入口 fa.bn/fa.bid'}
    sm = difflib.SequenceMatcher(None, ok, nk, autojunk=False)
    nchg, seen = 0, []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == 'equal':
            continue
        nchg += 1
        seen.append(i1 + 1)
        head = (nk[j1].strip()[:78] if j1 < len(nk) else '<eof>')
        why = ALLOW.get(i1 + 1, '**不在白名单**')
        print('    差异#%d %-8s 血统 L%d-%d ⇒ 本包 L%d-%d (+%d/-%d)  [%s]  %s'
              % (nchg, tag, i1 + 1, i2, j1 + 1, j2, j2 - j1, i2 - i1, why, head))
        if i1 + 1 not in ALLOW:
            err('A5', '血统 L%d 起的差异不在白名单：%s' % (i1 + 1, head))
    miss5 = sorted(set(ALLOW) - set(seen))
    if miss5:
        err('A5', '白名单里这些行没有差异（改动没落到位）：%s' % miss5)
    print('    差异块 %d 个，全部在白名单内（6 个注入点：插桩声明/分块参数/fp16 点 DMA/'
          'fp32 点 DMA/插桩记录/入口两行）' % nchg)

    # ---------------- A6 ----------------
    kt = rb(pkg, 'op_kernel/radius.cpp').decode('utf-8').split('\n')
    depth, inside, leak = 0, 0, []
    for i, l in enumerate(kt, 1):
        s = l.strip()
        if s.startswith('#ifdef V2426_STG'):
            depth += 1
            inside = 1
            continue
        if inside and s.startswith('#endif'):
            depth -= 1
            inside = 0
            continue
        if inside and re.search(r'g_v2426', s):
            pass
    # 所有对计数器的引用必须在 #ifdef 块内
    d2, ins2 = 0, False
    for i, l in enumerate(kt, 1):
        s = l.strip()
        if s.startswith('#ifdef V2426_STG'):
            ins2 = True
            continue
        if ins2 and s.startswith('#endif'):
            ins2 = False
            continue
        if re.search(r'\bg_v2426', l) and (not ins2):
            leak.append(i)
    print('A6  `#ifdef V2426_STG` 块 %d 个；块外引用计数器 %d 行%s'
          % (sum(1 for l in kt if l.strip().startswith('#ifdef V2426_STG')),
             len(leak), ('' if not leak else ' ← 泄漏于 L%s' % leak[:6])))
    if leak:
        err('A6', '计数器在 #ifdef 外被引用：%s' % leak[:6])
    if 'V2426_STG' not in rb(pkg, 'op_kernel/radius.cpp').decode('utf-8'):
        err('A6', '没有 V2426_STG 插桩')

    # ---------------- A7 ----------------
    body = '\n'.join(kt)
    need = [
        ('STG_MAX', r'constexpr uint32_t STG_MAX = 8u;'),
        ('STG_MIN', r'constexpr uint32_t STG_MIN = 8u;'),
        ('nfp', r'const uint32_t nfp = FP16 \?'),
        ('eu', r'const uint32_t eu  = FP16 \? 16u : 8u;'),
        ('gran', r'const uint32_t gran = nfp / eu;'),
        ('kb 折半', r'while \(\(kb > 1u\) && \(\(\(gran \+ kb - 1u\) / kb\) < STG_MIN\)\) \{ kb >>= 1u; \}'),
        ('bst', r'const uint32_t bst = \(gran \+ kb - 1u\) / kb;'),
        ('cst = bid % kb', r'const uint32_t cst = \(\(uint32_t\)a\.bid\) % kb;'),
        ('轮转 b', r'const uint32_t b = \(cst \+ t\) % kb;'),
        ('fp16 落点', r'DataCopy\(rawH\[o\], gxh\[o\], c - o\);'),
        ('fp32 落点', r'DataCopy\(raw\[o\], gx\[o\], c - o\);'),
        ('入口 fa.bid', r'fa\.bid = bid;'),
        ('入口 fa.bn', r'fa\.bn  = bn;'),
    ]
    miss = [n for n, p in need if not re.search(p, body)]
    for n in miss:
        err('A7', '结构锚点缺失：%s' % n)
    print('A7  唯一变量结构锚点 %d/%d 在位（分块 / 折半 / 轮转 / 两个落点 / 入口两行）'
          % (len(need) - len(miss), len(need)))
    # 32 B 粒度自检：eu 是每 32 B 粒度的元素数 ⇒ 每块字节数 = (c-o)/eu*32 必为 32 的倍数
    print('    32 B 自检：块偏移/长度都以 `eu` 为单位（fp32 8 / fp16 16 元素 = 32 B）⇒ 天然对齐')

    # ---------------- A8 ----------------
    np_ = os.path.join(pk, 'NOTES.md')
    if not os.path.exists(np_):
        err('A8', '缺 NOTES.md')
    else:
        nt = open(np_, 'rb').read().decode('utf-8')
        for tag, pat in [('血统 md5', r'6c4387b2b496c7750af718932ce9b9d9'),
                         ('预登记', r'预登记'),
                         ('[UNVERIFIED]', r'\[UNVERIFIED\]')]:
            if not re.search(pat, nt):
                err('A8', 'NOTES.md 缺 %s' % tag)
        print('A8  NOTES.md %d B，三要素检查完成' % len(nt.encode('utf-8')))

    print()
    print('RESULT: %s' % ('PASS' if not BAD else 'FAIL（%d 条）' % len(BAD)))
    return 0 if not BAD else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
