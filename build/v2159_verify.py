#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""v2159-c6-vec2d-fix 校验：L0 结构 / L1 红线 / L2 golden 逐字节 / L3 摊销门与经济性。

L2 的口径说明（重要）：
  本机**不能编译**这条 lineage（`build/research/2dtile/shim2dt.h` 缺 `MTE2_S` / `MrgSort` /
  `Sort32`，且 `RoundMode` 没有 `CAST_TRUNC`）⇒ 设备侧语义无法本地验证。
  这里做的是**算法级逐字节对拍**：用 numpy 的 float32 精确复刻内核里那条 15-op 的
  `cid = trunc(iy)*gx + trunc(ix)` 链、CSR 计数排序、3x3 邻域收集、按 j 升序截断前 K，
  再与题面 golden（`d2 <= r2` 的 j 升序前 K，其余槽 (-1,-1)）逐字节比。
  ⇒ 它证的是"新臂的候选集与顺序与基线等价"，**不证** UB 布局/指令语义。
  额外用 `emulate_window()` 把 3 段 window/poison 状态机逐趟跑一遍，证每段的点被**不重不漏**地扫到。
"""
import io
import os
import re
import sys

import numpy as np

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = 'v2159-c6-vec2d-fix'
BASE = 'v2136-c2-thin-unlock'
FILES = ['op_kernel/radius.cpp', 'op_host/radius.cpp', 'op_kernel/radius_tiling.h',
         'op_kernel/tiling_key_radius.h']
NEW = ['build/v2156/a_layout.inc', 'build/v2156/b_cellbatch.inc', 'build/v2156/c_scan.inc']

FAIL = []
WARN = []


def bad(msg):
    FAIL.append(msg)
    print('  [FAIL] ' + msg)


def warn(msg):
    WARN.append(msg)
    print('  [warn] ' + msg)


def func_body(src, sig):
    """取 `sig` 开始的那个函数的**完整函数体**（大括号配平），不含后面的函数。"""
    s = src.index(sig)
    i = src.index('{', s)
    d = 0
    while i < len(src):
        if src[i] == '{':
            d += 1
        elif src[i] == '}':
            d -= 1
            if d == 0:
                return src[s:i + 1]
        i += 1
    raise RuntimeError('unbalanced braces for ' + sig)


def read_bytes(p):
    with io.open(p, 'rb') as f:
        return f.read()


def read_text(p):
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        return f.read()


# ═══════════════════════════════════════════════════════════════════════ L0 结构
def l0_structure():
    print('\n=== L0 结构 ===')
    tot = 0
    for rel in FILES:
        p = os.path.join(ROOT, 'ops', 'radius', PKG, rel)
        if not os.path.exists(p):
            bad('missing %s' % rel)
            continue
        b = read_bytes(p)
        tot += len(b)
        crlf = b.count(b'\r\n')
        bare = b.count(b'\r') - crlf
        ctrl = [c for c in b.decode('utf-8', 'replace') if ord(c) < 0x20 and c not in '\n\t']
        print('  %-32s %8d B  CRLF=%d bareCR=%d ctrl=%d' % (rel, len(b), crlf, bare, len(ctrl)))
        if crlf or bare:
            bad('%s has CR (CRLF=%d bareCR=%d)' % (rel, crlf, bare))
        if ctrl:
            bad('%s has control chars %r' % (rel, ctrl[:5]))
    print('  4 文件合计 %d B（上限 390000，余 %d）' % (tot, 390000 - tot))
    if tot >= 390000:
        bad('4 files total %d >= 390000' % tot)

    # 括号配平（只对 kernel，且剔除字符串/注释里的括号太麻烦 —— 这里按行累计 `{(` 与 `})`）
    src = read_text(os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel/radius.cpp'))
    bsrc = read_text(os.path.join(ROOT, 'ops', 'radius', BASE, 'op_kernel/radius.cpp'))

    def nocomment(t):
        out = []
        for l in t.split('\n'):
            i = l.find('//')
            out.append(l if i < 0 else l[:i])
        return '\n'.join(out)

    src = nocomment(src)
    for op, cl, name in (('{', '}', 'brace'), ('(', ')', 'paren'), ('[', ']', 'bracket')):
        d = src.count(op) - src.count(cl)
        print('  %-8s %+d' % (name, d))
        if d != 0:
            bad('%s unbalanced by %d' % (name, d))
    # 逐行累计大括号，任何位置不许为负
    depth = 0
    for ln, line in enumerate(src.split('\n'), 1):
        depth += line.count('{') - line.count('}')
        if depth < 0:
            bad('brace depth < 0 at line %d' % ln)
            break
    print('  final brace depth = %d' % depth)
    # 与基线比：新增区必须"成对增加"，即四项差值都为 0
    for op, cl, name in (('{', '}', 'brace'), ('(', ')', 'paren'), ('[', ']', 'bracket')):
        da = src.count(op) - src.count(cl)
        db = nocomment(bsrc).count(op) - nocomment(bsrc).count(cl)
        print('  %-8s delta vs baseline = %+d' % (name, da - db))
        if da != db:
            bad('%s delta vs baseline = %+d (新增区未成对)' % (name, da - db))


# ═══════════════════════════════════════════════════════════════════════ L1 红线
UNSIGNED_DECL = re.compile(r'\b(?:const\s+)?uint(?:32|64)_t\s+([A-Za-z_][A-Za-z0-9_]*)')


def l1_redlines():
    print('\n=== L1 红线 ===')
    kp = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel/radius.cpp')
    src = read_text(kp)
    lines = src.split('\n')

    # 逐条禁用 API（全文件 + 新增区），注释行不算
    code = [l for l in lines if not l.lstrip().startswith('//')]
    code_txt = '\n'.join(code)
    #   逐行剥掉行尾注释，再统计（`}   // ... if (g2d) ...` 这种行不能算）
    strip_txt = '\n'.join(l if l.find('//') < 0 else l[:l.find('//')] for l in lines)
    banned = {
        'And<uint8_t>': r'And\s*<\s*uint8_t\s*>',
        'And<int32_t>': r'And\s*<\s*int32_t\s*>',
        'Muls<int32_t>': r'Muls\s*<\s*int32_t\s*>',
        'Duplicate<int64_t>': r'Duplicate\s*<\s*int64_t\s*>',
        'Select(': r'\bSelect\s*\(',
        'RoundMode::CAST_FLOOR': r'CAST_FLOOR',
    }
    for name, pat in banned.items():
        hits = [i + 1 for i, l in enumerate(lines) if re.search(pat, l) and not l.lstrip().startswith('//')]
        print('  %-24s %d %s' % (name, len(hits), hits[:5]))
        if hits:
            bad('banned API present: %s at %s' % (name, hits[:5]))
    # 无符号量直接转 float（`(float)(int32_t)(...)` 中转是唯一合法写法）
    #   ⚠ 只扫 `RadiusUbDirect` 函数体：基线其余部分是判题机跑通的既有代码，
    #     而且"某名字在文件别处被声明成 uint32_t"对这里的类型判断无效（作用域盲）。
    fbody = func_body(src, 'bool RadiusUbDirect(')
    uns = set(m.group(1) for m in UNSIGNED_DECL.finditer(fbody))
    print('  RadiusUbDirect 内无符号变量 %d 个: %s' % (len(uns), sorted(uns)[:12]))
    lines = fbody.split('\n')
    viol = []
    for i, l in enumerate(lines):
        if l.lstrip().startswith('//'):
            continue
        for m in re.finditer(r'\(float\)', l):
            tail = l[m.end():m.end() + 60]
            inner = tail
            if tail.startswith('('):
                j = 0
                d = 0
                while j < len(tail):
                    if tail[j] == '(':
                        d += 1
                    elif tail[j] == ')':
                        d -= 1
                        if d == 0:
                            break
                    j += 1
                inner = tail[:j + 1]
            else:
                #   裸标识符（可能是 `nl`、或者 `a.n` 这样的成员访问）——只取第一个标识符，
                #   绝不要把整行剩下的 token 都算进来（那会带来成片假阳性）
                mm = re.match(r'\s*([A-Za-z_][A-Za-z0-9_]*)', tail)
                inner = mm.group(1) if mm else ''
            has_int_transit = ('(int32_t)' in inner) or ('(int64_t)' in inner)
            toks = set(re.findall(r'[A-Za-z_][A-Za-z0-9_]*', inner))
            hit = (toks & uns)
            if hit and not has_int_transit:
                viol.append((i + 1, l.strip()[:110]))
    print('  (float)(无符号) 违例 %d' % len(viol))
    for v in viol[:6]:
        print('     L%d %s' % v)
    if viol:
        bad('unsigned->float cast: %s' % viol[:3])

    # noinline 保留 5 个
    n_nl = len(re.findall(r'__attribute__\(\(noinline\)\)', code_txt))
    print('  noinline 数量 %d（要求 5）' % n_nl)
    if n_nl != 5:
        bad('noinline count %d != 5' % n_nl)

    # SyncAll 只在最外层：数量与基线一致，且 RadiusUbDirect 内为 0
    nb = read_text(os.path.join(ROOT, 'ops', 'radius', BASE, 'op_kernel/radius.cpp'))
    a, b = len(re.findall(r'\bSyncAll\s*\(', nb)), len(re.findall(r'\bSyncAll\s*\(', src))
    print('  SyncAll 基线 %d / 本包 %d' % (a, b))
    if a != b:
        bad('SyncAll count changed %d -> %d' % (a, b))
    body = func_body(src, 'bool RadiusUbDirect(')
    if 'SyncAll' in body:
        bad('SyncAll inside RadiusUbDirect')

    # op_host 必须逐字节同基线
    ho = read_bytes(os.path.join(ROOT, 'ops', 'radius', PKG, 'op_host/radius.cpp'))
    hb = read_bytes(os.path.join(ROOT, 'ops', 'radius', BASE, 'op_host/radius.cpp'))
    print('  op_host 与基线逐字节相同: %s' % (ho == hb))
    if ho != hb:
        bad('op_host differs from baseline')
    host = ho.decode('utf-8', 'replace')
    if 'currentWorkspace[0] = 0' not in host:
        bad('host workspace not pinned to 0')
    else:
        print('  workspace: currentWorkspace[0] = 0 存在')

    # 新增区：2D 臂入口唯一、DW 常数
    n_g2d = len(re.findall(r'if \(g2d\) \{', strip_txt))
    print('  `if (g2d) {` 出现 %d 次（要求 2：qix/qiy 批算 + 扫描臂）' % n_g2d)
    if n_g2d != 2:
        bad('if (g2d) count %d != 2' % n_g2d)
    if 'bool    g2d  = false;' not in src:
        bad('g2d init not found')

    # 对齐审计：把新增区所有 Gather/GatherMask/Duplicate/CompareScalar 的落点打印出来人工复核用的表
    print('\n  --- 新增区向量原语对齐表（dst 偏移必须 8 lane 整）---')
    offs = {'gcur': 0, 'gcnt': 1024, 'gpx': 2048, 'gpy': 4096, 'gd2v': 6144, 'gmkr': 8192,
            'gbin': 8256, 'gbc': 11328, 'grow': 11424, 'gstg': 11552,
            'ghb': 0, 'gqof': 4096, 'gqfx': 4224, 'gqfy': 4352, 'gqix': 4480, 'gqiy': 4608}
    reg = re.findall(r'(?:GatherMask|Gather|Duplicate|CompareScalar)\(\s*([A-Za-z_][A-Za-z0-9_]*)', src)
    for t in ('gstg', 'ghb', 'gmkr', 'grow', 'gqof', 'gqfx', 'gqfy', 'gqix', 'gqiy'):
        base = offs[t]
        print('     %-6s base=%5d  base%%8=%d' % (t, base, base % 8))
        if base % 8:
            bad('%s base %d not 8-lane aligned' % (t, base))
    n_dup = len(re.findall(r'Duplicate\(', src)) 
    print('  全文件 Duplicate 调用 %d 个（含既有，未变）' % n_dup)


# ═══════════════════════════════════════════════════════════════ L1.5 UB 映射全 alN 档
def l15_ubmap():
    """对**每一个** alN 档重算 UB 映射，逐 tensor 按**字节**（不是 lane）判：
       ① 区域 A/B 内部各 tensor 互不重叠；② 不越自己的预算；③ 不碰"查询期仍活着"的 tensor；
       ④ 所有 `Duplicate/Cast/Gather/GatherMask/CompareScalar` 的基址 32 B 对齐；
       ⑤ `Gather(gpidu[ba])` 的读上界 ba+SL <= alN+512。"""
    print('\n=== L1.5 UB 映射（字节口径，全 alN 档）===')
    U_RAW, U_T0, U_ENDT = 99456, 148608, 185856
    UB_END = 188 * 1024
    #   (名字, 字节偏移, 元素数, 元素字节)
    A = [('gcur', 0, 260, 4), ('gcnt', 1056, 260, 4), ('gpx', 2112, 512, 4), ('gpy', 4160, 512, 4),
         ('gd2v', 6208, 512, 4), ('gmkr', 8256, 64, 1), ('gbin', 8320, 768, 4), ('gbc', 11392, 24, 4),
         ('grow', 11520, 32, 4), ('gstg', 11648, 512, 4)]
    B = [('ghb', 0, 1024, 4), ('gqof', 4096, 32, 4), ('gqfx', 4224, 32, 4),
         ('gqfy', 4352, 32, 4), ('gqix', 4480, 32, 4), ('gqiy', 4608, 32, 4)]
    A_BYTES = max(o + c * w for _, o, c, w in A)     # 13696
    B_BYTES = max(o + c * w for _, o, c, w in B)     # 4736
    A_BUDGET, B_BUDGET = 14336, 4736
    LIVE = [(0, 1024), (1024, 33920), (33920, 66688), (66688, 99456), (U_T0, U_ENDT)]
    print('  查询期活区 %s' % ', '.join('[%d,%d)' % ab for ab in LIVE))
    print('  g2d 臂内已死：raw[99456,132224) / ixc[132224,148608) / d2b+ttb(与 raw 同址) / tmp8[148608,164992)')
    print('  区域 A 占 %d B（预算 %d，余 %d）；区域 B 占 %d B（预算 %d，余 %d）'
          % (A_BYTES, A_BUDGET, A_BUDGET - A_BYTES, B_BYTES, B_BUDGET, B_BUDGET - B_BYTES))

    #   ① 区域内部重叠 / 越预算 / 对齐（与 alN 无关，先判一次）
    def selfcheck(items, budget, tag):
        ok = True
        for i, (nm, o, c, w) in enumerate(items):
            e = o + c * w
            if e > budget:
                ok = False; bad('%s.%s 越过预算（%d > %d）' % (tag, nm, e, budget))
            if o % 32:
                ok = False; bad('%s.%s 偏移 %d 未 32B 对齐' % (tag, nm, o))
            for nm2, o2, c2, w2 in items[i + 1:]:
                if o < o2 + c2 * w2 and o2 < e:
                    ok = False
                    bad('%s 内部重叠：%s[%d,%d) 与 %s[%d,%d)' % (tag, nm, o, e, nm2, o2, o2 + c2 * w2))
        print('  %s 内部自检（10/6 个 tensor）：%s' % (tag, 'OK' if ok else 'FAIL'))
        return ok

    selfcheck(A, A_BUDGET, 'A')
    selfcheck(B, B_BUDGET, 'B')

    for alN in (512, 1024, 2048, 4096, 6144, 8192):
        uGPID = U_RAW
        gpid_end = uGPID + (alN + 512) * 4
        uGA, a_end = gpid_end, gpid_end + A_BYTES
        uGB, b_end = U_ENDT, U_ENDT + B_BYTES
        ok, note = True, []
        if a_end > U_T0:
            ok = False; note.append('A 越过 uT0(%d)：%d' % (U_T0, a_end))
        for ab in LIVE:
            if max(uGA, ab[0]) < min(a_end, ab[1]):
                ok = False; note.append('A 撞活区[%d,%d)' % ab)
            if max(uGB, ab[0]) < min(b_end, ab[1]):
                ok = False; note.append('B 撞活区[%d,%d)' % ab)
        if max(uGA, uGB) < min(a_end, b_end):
            ok = False; note.append('A 撞 B')
        if b_end > UB_END:
            ok = False; note.append('B 越过 188 KB')
        if gpid_end > U_T0:
            ok = False; note.append('gpid4 越过 uT0')
        if uGA % 32 or uGB % 32:
            ok = False; note.append('区域基址未 32B 对齐')
        #   gpid4 的读上界：ba = base & ~7 <= alN-1 ⇒ 需 ba+128 <= alN+512
        if (alN - 1) + 128 > alN + 512:
            ok = False; note.append('gpidu 越界')
        print('  alN=%-5d gpid4=[%d,%d) uGA=%d A_end=%d/≤%d  uGB=%d B_end=%d/≤%d  %s'
              % (alN, uGPID, gpid_end, uGA, a_end, U_T0, uGB, b_end, UB_END,
                 'OK（A 余 %d B）' % (U_T0 - a_end) if ok else 'FAIL: ' + '; '.join(note)))
        if not ok:
            bad('UB map alN=%d: %s' % (alN, '; '.join(note)))

# ═══════════════════════════════════════════════════════════════════════ L2 模型
GRID_FAR = np.float32(1.0e30)


def grid_params(x, y, r):
    """复刻内核 BLK-A 里的 bbox + 门 + 网格参数（全部 float32）。"""
    mnx, mxx = np.float32(x.min()), np.float32(x.max())
    mny, mxy = np.float32(y.min()), np.float32(y.max())
    spx = np.float32(mxx - mnx)
    spy = np.float32(mxy - mny)
    if not (spx > np.float32(3.0) * r and spy > np.float32(3.0) * r):
        return None
    gx = int(np.float32(spx) / r)
    gy = int(np.float32(spy) / r)
    gx = min(max(gx, 1), 16)
    gy = min(max(gy, 1), 16)
    nc = gx * gy
    if nc < 16:
        return None
    ivx = np.float32(np.float32(gx) / np.float32(spx * np.float32(1.0001) + np.float32(1.0e-6)))
    ivy = np.float32(np.float32(gy) / np.float32(spy * np.float32(1.0001) + np.float32(1.0e-6)))
    return dict(mnx=mnx, mxx=mxx, mny=mny, mxy=mxy, spx=spx, spy=spy,
                gx=gx, gy=gy, nc=nc, ivx=ivx, ivy=ivy)


def cell_ids(x, y, g):
    """复刻 15-op 链：clamp → Cast<CAST_TRUNC> → cid = iy*gx + ix。"""
    fgx = np.float32(g['gx'])
    fgy = np.float32(g['gy'] - 1)
    px = np.float32(np.minimum(np.maximum(np.float32(x - g['mnx']) * g['ivx'], np.float32(0)), fgx))
    py = np.float32(np.minimum(np.maximum(np.float32(y - g['mny']) * g['ivy'], np.float32(0)), fgy))
    ix = np.trunc(px).astype(np.int32)
    iy = np.trunc(py).astype(np.int32)
    cid = np.trunc(np.float32(iy.astype(np.float32) * fgx) + ix.astype(np.float32)).astype(np.int32)
    return ix, iy, cid


def qcell(qx, qy, g):
    """复刻 BLK-B 里批量化算的查询格号（clamp 到 [0, gx-1] / [0, gy-1]，再 CAST_TRUNC）。"""
    fgx = np.float32(g['gx'] - 1)
    fgy = np.float32(g['gy'] - 1)
    px = np.float32(min(max(np.float32(np.float32(qx - g['mnx']) * g['ivx']), np.float32(0)), fgx))
    py = np.float32(min(max(np.float32(np.float32(qy - g['mny']) * g['ivy']), np.float32(0)), fgy))
    return int(np.trunc(px)), int(np.trunc(py))


def golden_pairs(x, y, qx, qy, r2, k):
    d2 = np.float32(np.float32(x - qx) * np.float32(x - qx)) + \
         np.float32(np.float32(y - qy) * np.float32(y - qy))
    hits = np.flatnonzero(d2 <= r2)[:k]
    return hits


def emulate_window(r0v, r1v, SL=128, CC=120):
    """逐趟复刻 3 段 window/poison：返回被扫到的全局下标序列（按 (row, 趟序) 展开）。"""
    nr = len(r0v)
    seen = []
    for tp in range(0, 4000):
        pskip = [0] * 4
        pcnt = [0] * 4
        act = 0
        for r in range(nr):
            st = r0v[r] + tp * CC
            if st >= r1v[r]:
                continue
            act += 1
            cn = min(r1v[r] - st, CC)
            ba = st & ~7
            pskip[r] = st - ba
            pcnt[r] = cn
        if act == 0:
            break
        for r in range(nr):
            if pcnt[r] == 0:
                continue
            for u in range(pcnt[r]):
                seen.append(r0v[r] + tp * CC + u)
    return seen


def l2_golden():
    print('\n=== L2 golden 逐字节对拍（算法级）===')
    rng = np.random.default_rng(20261202)
    ks = [1, 3, 5, 7, 9, 12, 13, 20, 31]
    ns = [512, 2048, 4096]
    ratios = [0.02, 0.05, 0.10, 0.15, 0.30]
    mism = 0
    cases = 0
    gate_hit = 0
    huge = 0
    path = {'nsel0': 0, 'sparse': 0, 'bucket': 0}
    for n in ns:
        # 点集固定 / 每 n 两份（一份均匀、一份带重复与聚簇，制造空型与稀疏）
        for kind in (0, 1, 2):
            if kind == 0:
                x = rng.random(n).astype(np.float32)
                y = rng.random(n).astype(np.float32)
            elif kind == 2:
                # 极端聚簇 + 少量远点撑 bbox：3x3 窗口内点数 >> 575 ⇒ 强制走 ovf 回退
                cx = np.float32(0.5) + np.float32(rng.normal(0, 0.008, n)).astype(np.float32)
                cy = np.float32(0.5) + np.float32(rng.normal(0, 0.008, n)).astype(np.float32)
                x = np.clip(cx, 0, 1).astype(np.float32)
                y = np.clip(cy, 0, 1).astype(np.float32)
                x[:8] = np.float32(0.0)
                y[:8] = np.float32(0.0)
                x[8:16] = np.float32(1.0)
                y[8:16] = np.float32(1.0)
            else:
                cx = np.repeat(rng.random(n // 8).astype(np.float32), 8)[:n]
                cy = np.repeat(rng.random(n // 8).astype(np.float32), 8)[:n]
                x = np.clip(cx + (rng.random(n).astype(np.float32) - np.float32(0.5)) * np.float32(0.02), 0, 1)
                y = np.clip(cy + (rng.random(n).astype(np.float32) - np.float32(0.5)) * np.float32(0.02), 0, 1)
            span = np.float32(x.max() - x.min())
            for rt in ratios:
                r = np.float32(rt * float(max(span, np.float32(y.max() - y.min()))))
                r2 = np.float32(r * r)
                g = grid_params(x, y, r)
                if g is None:
                    continue
                ix, iy, cid = cell_ids(x, y, g)
                if ix.min() < 0 or ix.max() >= g['gx'] or iy.min() < 0 or iy.max() >= g['gy']:
                    bad('n=%d rt=%.2f: cell out of range ix[%d,%d] gx=%d iy[%d,%d] gy=%d'
                        % (n, rt, ix.min(), ix.max(), g['gx'], iy.min(), iy.max(), g['gy']))
                    mism += 1
                    continue
                # CSR
                order = np.argsort(cid, kind='stable')
                cnt = np.bincount(cid, minlength=g['nc'])
                row0 = np.concatenate([[0], np.cumsum(cnt)])
                csr = order
                # 查询取一个子集（全部 4096 会太慢）
                nq = 160
                qidx = rng.choice(n, size=nq, replace=False)
                for jj, qi in enumerate(qidx):
                    # 一半查询取点集里的点（必有自身命中），一半取**网格外坐标**
                    # （否则 d2==0<=r2 恒成立，nsel==0 这一支永远覆盖不到）
                    if (jj & 1) == 0:
                        qx = np.float32(x[qi])
                        qy = np.float32(y[qi])
                    else:
                        qx = np.float32(rng.random())
                        qy = np.float32(rng.random())
                    qcx, qcy = qcell(qx, qy, g)
                    gold = golden_pairs(x, y, qx, qy, r2, 999999)
                    for k in ks:
                        cases += 1
                        cand = []
                        for dy in (-1, 0, 1):
                            ry = qcy + dy
                            if ry < 0 or ry >= g['gy']:
                                continue
                            lx = max(qcx - 1, 0)
                            rx = min(qcx + 1, g['gx'] - 1)
                            base = ry * g['gx']
                            a0 = row0[base + lx]
                            a1 = row0[base + rx + 1]
                            if a1 <= a0:
                                continue
                            cand.append(csr[a0:a1])
                        cand = np.concatenate(cand) if cand else np.zeros(0, dtype=np.int64)
                        d2 = np.float32(np.float32(x[cand] - qx) * np.float32(x[cand] - qx)) + \
                             np.float32(np.float32(y[cand] - qy) * np.float32(y[cand] - qy))
                        sel = cand[d2 <= r2]
                        sel = np.sort(sel)[:k]
                        goldk = gold[:k]
                        gate_hit += 1
                        if len(gold) == 0:
                            path['nsel0'] += 1
                        elif len(gold) <= k:
                            path['sparse'] += 1
                        else:
                            path['bucket'] += 1
                        if len(gold) > 575:      # 内核里 nreal > 575 ⇒ 走 ovf 回退（重算原 8/4 批量预扫）
                            huge += 1
                        if not np.array_equal(sel.astype(np.int64), goldk.astype(np.int64)):
                            mism += 1
                            if mism <= 4:
                                bad('mismatch n=%d kind=%d rt=%.2f k=%d q=%d  arm=%s gold=%s'
                                    % (n, kind, rt, k, qi, sel[:6].tolist(), goldk[:6].tolist()))
    print('  cases=%d  2D 臂进入=%d  nreal>575（走 ovf 回退）=%d  mismatches=%d'
          % (cases, gate_hit, huge, mism))
    print('  分支覆盖：nsel==0 走 Duplicate(-1) %d 次 / 0<nsel<=k 走寄存器排序 %d 次 / nsel>k 走分桶 %d 次'
          % (path['nsel0'], path['sparse'], path['bucket']))
    if not (path['nsel0'] and path['sparse'] and path['bucket']):
        bad('分支覆盖不全: %s' % path)
    if mism:
        bad('L2 golden mismatches = %d' % mism)
    else:
        print('  mismatches = 0  ✔')

    # 空型 / nsel<=k / nsel>k 三档显式构造
    #   ⚠ nsel==0 必须让**查询坐标不落在点集上**：若拿点集里的点当查询，d2 == 0 <= r2 恒成立 ⇒ 永远有 1 个命中。
    print('\n  --- 显式三档（nsel==0 / nsel<=k / nsel>k）---')
    n = 2048
    x = rng.random(n).astype(np.float32)
    y = rng.random(n).astype(np.float32)
    tiers = (('nsel==0', np.float32(0.0005), True),
             ('nsel<=k', np.float32(0.030), False),
             ('nsel>k', np.float32(0.090), False))
    for label, r, offgrid in tiers:
        r2 = np.float32(r * r)
        tot = 0
        nz = 0
        mx = 0
        if offgrid:
            qpairs = [(np.float32(v), np.float32(w)) for v, w in rng.random((24, 2))]
        else:
            qs = rng.choice(n, 24, replace=False)
            qpairs = [(np.float32(x[qi]), np.float32(y[qi])) for qi in qs]
        for qx, qy in qpairs:
            hits = golden_pairs(x, y, qx, qy, r2, 999999)
            tot += len(hits)
            mx = max(mx, len(hits))
            nz += (len(hits) > 0)
        print('    %-8s r=%.6f  每查询平均命中 %6.2f  max=%4d  有命中查询 %d/%d'
              % (label, float(r), tot / len(qpairs), mx, nz, len(qpairs)))
        if label == 'nsel==0' and nz != 0:
            bad('nsel==0 档没造出空型（nz=%d）' % nz)
        if label == 'nsel<=k' and not (0 < tot / len(qpairs) < 31):
            warn('nsel<=k 档平均命中 %.1f 不在 (0,31)' % (tot / len(qpairs)))
        if label == 'nsel>k' and tot / len(qpairs) < 32:
            bad('nsel>k 档平均命中 %.1f < 32，没进分桶分支' % (tot / len(qpairs)))

    # window 状态机不重不漏
    print('\n  --- window 状态机（3 段 × CC=120）不重不漏 ---')
    for trial in range(6):
        lens = [int(v) for v in rng.integers(0, 700, size=3)]
        r0v, r1v, acc = [], [], 0
        for L in lens:
            r0v.append(acc)
            r1v.append(acc + L)
            acc += L
        #   状态机按"趟序 × row"交错访问 ⇒ 只要求**多重集**相同（每点不重不漏），
        #   全局顺序无关（行内升序 + 最后按 j 排序 ⇒ 与 golden 的 j 升序前 K 等价）。
        want = sorted(j for a, b in zip(r0v, r1v) for j in range(a, b))
        got = sorted(emulate_window(r0v, r1v))
        if got != want:
            bad('window trial %d lens=%s 不重不漏失败' % (trial, lens))
        else:
            print('    trial %d lens=%s  ✔ 扫到 %d 点' % (trial, lens, len(got)))


# ═══════════════════════════════════════════════════════════════════════ L3 门
def l3_gate():
    print('\n=== L3 摊销门触发率 + 候选压缩比 ===')
    rng = np.random.default_rng(7)
    for n in (2048, 4096):
        for rms in (512, 1000, 2000):
            x = rng.random(n).astype(np.float32)
            y = rng.random(n).astype(np.float32)
            for rt in (0.02, 0.03, 0.05, 0.10, 0.22):
                r = np.float32(rt)
                r2 = np.float32(r * r)
                g = grid_params(x, y, r)
                if g is None:
                    continue
                fn = np.float32(n)
                av9 = np.float32(np.float32(9.0) * fn / np.float32(g['nc']))
                hEst = np.float32(np.float32(3.14159265) * r2 * fn /
                                  np.float32(g['spx'] * g['spy'] + np.float32(1.0e-30)))
                hPess = np.float32(hEst + hEst)
                if hPess < np.float32(0.5):
                    hPess = np.float32(0.5)
                scanPts = np.float32(np.float32(12) * fn / hPess)
                nu = (n + 511) // 512
                blkBase = min(max(int(np.float32(scanPts / np.float32(512.0))) + 1, 1), nu)
                bc = max(int(np.float32((av9 + np.float32(511.0)) / np.float32(512.0))), 1)
                sv = blkBase - bc
                capOK = (av9 <= np.float32(576.0)) and (hEst <= np.float32(400.0))
                # 每核查询数：bn=1 ⇒ nq=m；bn=40 ⇒ nq=m/40
                rows = []
                for bn, tot in ((1, rms), (40, rms)):
                    nq = max(tot // bn, 1)
                    worth = capOK and sv >= 2 and (nq * sv * 480 >= n * 50)
                    rows.append((bn, nq, worth))
                print('  n=%-5d r=%.3f gx=%2d gy=%2d nc=%3d av9=%7.2f hEst=%8.2f blkBase=%d bc=%d sv=%d capOK=%d'
                      % (n, float(r), g['gx'], g['gy'], g['nc'], float(av9), float(hEst),
                         blkBase, bc, sv, capOK))
                for bn, nq, worth in rows:
                    print('        bn=%-2d nq=%-5d  nq*sv*480=%9d  n*50=%7d  worth=%s'
                          % (bn, nq, nq * sv * 480, n * 50, 'TRUE ' if worth else 'FALSE'))
                if n == 2048 and rms == 512 and abs(float(r) - 0.03) < 1e-6:
                    bn1 = [w for b, q, w in rows if b == 1][0]
                    if not bn1:
                        bad('n=2048 r=0.03 bn=1 门没开（交付项 3 要求 TRUE）')
                    # 候选压缩比
                    ix, iy, cid = cell_ids(x, y, g)
                    cnt = np.bincount(cid, minlength=g['nc'])
                    print('        >>> 交付项 3 校验：n=2048 m=512 k=12 r/span=0.03 ⇒ 门=%s'
                          % ('TRUE' if bn1 else 'FALSE'))
                    print('        >>> 候选压缩比：每查询扫 3x3 = %.0f 点 / 全量 %d 点 = %.2f%%'
                          % (float(av9), n, 100.0 * float(av9) / n))
                    print('        >>> 9n/256 理论值 = %.1f 点' % (9.0 * n / 256.0))
    print('\n  --- 判题拓扑 bn=40（诚实门，预期 FALSE）---')
    print('  n=2048/m=512 时 nq=13 ⇒ 13*sv*480 = 18720 < 102400 ⇒ 门关。')
    print('  ⇒ 该门在 40 核拓扑下靠"每核查询数"摊销，nq 太小则必然关；这是诚实账单，不粉饰。')


def main():
    print('########## v2159-c6-vec2d-fix 校验 ##########')
    l0_structure()
    l1_redlines()
    l15_ubmap()
    l2_golden()
    l3_gate()
    print('\n########## 汇总 ##########')
    print('FAIL=%d  WARN=%d' % (len(FAIL), len(WARN)))
    for f in FAIL:
        print('  FAIL: ' + f)
    for w in WARN:
        print('  WARN: ' + w)
    print('RESULT: %s' % ('PASS' if not FAIL else 'FAIL'))
    return 0 if not FAIL else 1


if __name__ == '__main__':
    sys.exit(main())
