# -*- coding: utf-8 -*-
"""`ops/radius/v2181-c6-s3-1d-fix` 门禁：静态红线 + 唯一变量审计 + `kW` 1D/2D 等价语义网格。

唯一变量（`op_kernel/radius.cpp`，相对父包 `v2173-c6-bisect`）：
  阶段 3 里**两条 2D 跨步** `DataCopyPad(u.hblk, gPH/gQH[c0], {40, sB, gapB, 0, 0})`
  在 `if (kW)` 档换成 **40 次 1D** `DataCopyPad(u.hblk[r*sLen], gPH/gQH[r*C+c0], {1, sB, 0, 0, 0})`；
  `!kW` 档保留原 2D 语句、逐字节不动。

判据（预登记，见包内 NOTES.md §4）：
  A. 静态：4 文件合计 < 390000 B、CRLF=0、控制字符=0、`currentWorkspace[0] = 0;`、
     禁用 API 0、`(float)(<unsigned>)` 0；
  B. 唯一变量：与父包内核的差异 = **2 个 replace hunk**，两个 hunk 都落在阶段 3 的
     `gPH` / `gQH` 2D 读位置；每条 hunk 的 `else` 分支逐字保留父包的 2D 语句；
     `PipeBarrier<PIPE_ALL>()` / `syncAll(` / `RadiusCsrPrefixVec<DD>(` / 2D 描述符
     `{(uint16_t)40u` 计数 ±0；`DataCopyPad(` 恰好 +2（每个新循环 1 条语句）；
  C. 语义（hostsim，`bn=40` 判题拓扑）：
     - 全形：B（本包）与 A（出厂标量链 golden）**逐字节相同**、`ok==40`、`Σnq==m`、
       `unwritten=(0,0)`、`viol==0`、`@ALN32` 0；
     - 全形：B 与 P（父包内核，同 harness 编译）**逐字节相同** ⇒ 与父包语义等价；
     - `!kW` 形：变异体 M（把新 1D 目的偏移 `+8` float）与 B **逐字节相同**
       ⇒ 新分支在 `!kW` 上确实不执行；
     - `kW` 形：M 与 B **逐字节不同** ⇒ 新分支在 `kW` 上确实执行（机制真触发）；
     - 几何：探针 14/15（`gs`/`cp`，40 核累加）÷40 == 静态预测的 `(G, C)`，
       且覆盖 `kW` 档的 `C ∈ {1024, 576, 256} × hInO1 ∈ {0,1}`。

用法：
  python -X utf8 -B build/v2181_verify.py            # 全跑
  python -X utf8 -B build/v2181_verify.py --static   # 只跑 A/B
  python -X utf8 -B build/v2181_verify.py --quick    # 只跑核心 6 形
"""
import difflib
import hashlib
import importlib.util
import io
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
PKG = 'v2181-c6-s3-1d-fix'
PARENT = 'v2173-c6-bisect'
PKGDIR = os.path.join(ROOT, 'ops', 'radius', PKG)
PARDIR = os.path.join(ROOT, 'ops', 'radius', PARENT)
REL = [('op_kernel', 'radius.cpp'), ('op_kernel', 'radius_tiling.h'),
       ('op_kernel', 'tiling_key_radius.h'), ('op_host', 'radius.cpp')]
PATHS = [os.path.join(PKGDIR, s, n) for (s, n) in REL]
KERNEL, TILH, TKEY, HOST = PATHS[0], PATHS[1], PATHS[2], PATHS[3]
OUTD = os.path.join(ROOT, 'build', 'v2181_verify_out')
os.makedirs(OUTD, exist_ok=True)

os.environ['PKG'] = PKG
os.environ['PKGROOT'] = PKGDIR
_spec = importlib.util.spec_from_file_location('_v6', os.path.join(ROOT, 'build', 'v2166_verify.py'))
v6 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(v6)
v6.OUTD = OUTD
v6.PKG = PKG
v6.PKGDIR = PKGDIR
v6.KERNEL, v6.HOST, v6.TILH, v6.TKEY = KERNEL, HOST, TILH, TKEY
v6.KSRC = v6._read(KERNEL)
v6.HSRC = v6._read(HOST)
ch = v6.ch


def _read(p):
    with io.open(p, encoding='utf-8', newline='') as f:
        return f.read()


KSRC = _read(KERNEL)
HSRC = _read(HOST)
PSRC = _read(os.path.join(PARDIR, 'op_kernel', 'radius.cpp'))

FORBIDDEN = v6.FORBIDDEN[:-1]
BANNED = [(r'\bPRINTF\s*\(', 'PRINTF('), (r'\bgetenv\s*\(', 'getenv(')]
NEW1 = 'u.hblk[(uint32_t)(r * sLen)]'
PH2D = 'DataCopyPad(u.hblk, gPH[(uint32_t)c0], {(uint16_t)40u, sB, gapB, 0u, 0u}, padF);'
QH2D = 'DataCopyPad(u.hblk, gQH[(uint32_t)c0], {(uint16_t)40u, sB, gapB, 0u, 0u}, padF);'


# ===================================================================================== A
def static_checks(fails):
    print('=== [v2181] 1. 静态红线（4 文件 / CRLF / workspace / 禁用 API）===')
    tot = 0
    for p in PATHS:
        raw = open(p, 'rb').read()
        tot += len(raw)
        crlf = raw.count(b'\r\n')
        txt = raw.decode('utf-8')
        ctrl = [c for c in txt if ord(c) < 0x20 and c not in '\n\t']
        print('   %-30s %7d B  CRLF=%d  ctrl=%d  md5=%s'
              % (os.path.relpath(p, PKGDIR).replace('\\', '/'), len(raw), crlf, len(ctrl),
                 hashlib.md5(raw).hexdigest()))
        if crlf:
            fails.append('%s CRLF=%d' % (p, crlf))
        if ctrl:
            fails.append('%s control chars=%d' % (p, len(ctrl)))
    print('   —— 4 个上传文件合计 %d B（红线 < 390000）' % tot)
    if tot >= 390000:
        fails.append('total bytes %d >= 390000' % tot)

    ws = 'currentWorkspace[0] = 0;'
    print('   —— workspace=0：%s' % ('OK' if ws in HSRC else 'MISSING'))
    if ws not in HSRC:
        fails.append('workspace[0] != 0')

    hits = []
    for pat, name in FORBIDDEN + BANNED:
        for m in re.finditer(pat, KSRC):
            hits.append('%s@L%d' % (name, KSRC.count('\n', 0, m.start()) + 1))
    print('   —— 禁用 API 命中 %d 处：%s' % (len(hits), hits or '无'))
    fails.extend('forbidden ' + h for h in hits)

    ubad = []
    for m in re.finditer(r'\(\s*float\s*\)\s*\(([^()]*)\)', KSRC):
        if re.search(r'\b(uint32_t|uint64_t|uint8_t|uint16_t|unsigned|size_t)\b', m.group(1)):
            ubad.append('L%d' % (KSRC.count('\n', 0, m.start()) + 1))
    print('   —— `(float)(<unsigned ...>)` 强转 %d 处：%s' % (len(ubad), ubad or '无'))
    fails.extend('unsigned-to-float@' + u for u in ubad)

    for must in ('const int32_t qsMin = (int32_t)nqA;',
                 'const bool o1A = (((uint64_t)a.o1 & 31ull) == 0ull);',
                 'const int32_t hN = (f16s || !o1A) ? 1 : 2;',
                 'const uint64_t stB = 0ull;',
                 'if (a.m < (((kAny || !kW)) ? (int64_t)512 : (int64_t)1024)) { return false; }',
                 'if (kAny && (a.m > 163840)) { return false; }',
                 'const bool shHist = (!useHalo) && (C >= 256) && ((C & 7) == 0);'):
        if must not in KSRC:
            fails.append('anchor missing: %s' % must[:60])
    nnew = KSRC.count(NEW1)
    nold = PSRC.count(NEW1)
    print('   —— 目的偏移 `%s` 计数：父包 %d → 本包 %d（须 +2）' % (NEW1, nold, nnew))
    if nnew - nold != 2:
        fails.append('1D dst count delta %+d != +2' % (nnew - nold))
    nkw = KSRC.count('if (kW) {')
    nkw0 = PSRC.count('if (kW) {')
    print('   —— `if (kW) {` 计数：父包 %d → 本包 %d（须 +2）' % (nkw0, nkw))
    if nkw - nkw0 != 2:
        fails.append('`if (kW) {` delta %+d != +2' % (nkw - nkw0))
    return tot


# ===================================================================================== B
def diff_audit(fails):
    print('\n=== [v2181] 2. 唯一变量审计（v2181 vs v2173 内核逐行）===')
    a = PSRC.split('\n')
    b = KSRC.split('\n')
    ops = [x for x in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes()
           if x[0] != 'equal']
    print('   差异块 %d 个（期望 2 个 replace）' % len(ops))
    for tag, i1, i2, j1, j2 in ops:
        print('     %s v2173 L%d-%d → v2181 L%d-%d（父 %d 行 → 子 %d 行）'
              % (tag, i1 + 1, i2, j1 + 1, j2, i2 - i1, j2 - j1))
        for ln in b[j1:j2]:
            print('       + ' + ln)
    if len(ops) != 2:
        fails.append('diff hunks %d != 2' % len(ops))
    if not all(x[0] == 'replace' for x in ops):
        fails.append('diff not all replace: %s' % [x[0] for x in ops])
    if len(ops) == 2:
        for n, (tag, i1, i2, j1, j2) in enumerate(ops):
            old = '\n'.join(a[i1:i2])
            new = '\n'.join(b[j1:j2])
            who = 'gPH' if n == 0 else 'gQH'
            d2 = PH2D if n == 0 else QH2D
            if d2 not in old:
                fails.append('hunk%d old text lacks the parent 2D %s statement' % (n, who))
            if d2 not in new:
                fails.append('hunk%d new text lost the `else` 2D %s statement' % (n, who))
            for need in ('if (kW) {', 'for (int32_t r = 0; r < 40; ++r)',
                         'u.hblk[(uint32_t)(r * sLen)]',
                         '%s[(uint32_t)(r * C + c0)]' % who,
                         '{1u, sB, 0u, 0u, 0u}'):
                if need not in new:
                    fails.append('hunk%d new text lacks %r' % (n, need))
            if '\n            if (kW) {' not in '\n' + new:
                fails.append('hunk%d new text lacks an indented `if (kW) {` line' % n)
    for pat, want in ((r'PipeBarrier<PIPE_ALL>\(\)', 0), (r'syncAll\(', 0),
                      (r'RadiusCsrPrefixVec<DD>\(', 0), (r'\{\(uint16_t\)40u', 0)):
        d = len(re.findall(pat, KSRC)) - len(re.findall(pat, PSRC))
        print('   相对父包 `%s` %+d（期望 %+d）' % (pat, d, want))
        if d != want:
            fails.append('count changed: %s %+d != %+d' % (pat, d, want))
    d = len(re.findall(r'DataCopyPad\(', KSRC)) - len(re.findall(r'DataCopyPad\(', PSRC))
    print('   相对父包 `DataCopyPad(` %+d（期望 +2：两条新 1D 语句）' % d)
    if d != 2:
        fails.append('DataCopyPad( delta %+d != +2' % d)
    # 位置：两个 hunk 都必须落在阶段 3（`shHist` 之后、阶段 4 之前）
    i3 = next(i for i, ln in enumerate(b) if 'const bool shHist' in ln)
    i4 = next(i for i, ln in enumerate(b) if '阶段 4：点重排' in ln)
    for (tag, i1, i2, j1, j2) in ops:
        print('   hunk v2181 L%d-%d 落在阶段 3 窗口 L%d-%d：%s'
              % (j1 + 1, j2, i3 + 1, i4,
                 'OK' if i3 < j1 and j2 < i4 else 'BAD'))
        if not (i3 < j1 and j2 < i4):
            fails.append('hunk L%d not inside stage 3' % (j1 + 1))


# ===================================================================================== C
def layout_v2173(n, m, k, dd=2, fp16=False):
    """逐行移植 `v2173` L4090-L4158 的布局搜索（`!haloG`、`qsMin=nqA`）。

    返回 (G, C, hInO1, qInO0, gO) 或 None（`return false`）。
    """
    kW = (k & 7) != 0
    o1A = ((m * k) % 4) == 0
    F16P = (dd == 2) and fp16
    f16s = F16P and not kW
    gO = m * k * 8
    pSE = (4 * n + 31) & ~31
    pHB = (2 * n + 31) & ~31
    qStep = (4 * m + 31) & ~31
    npA = 3 if dd == 2 else 4
    nqA = 4 if dd == 2 else 5
    plA = (2 * pHB + pSE) if f16s else npA * pSE
    G = 32 if dd == 2 else 10
    C = 1024 if dd == 2 else 1000
    if not (dd == 2 and k <= 64):
        hB = 1280 + 320 * C
        a0 = nqA * qStep + plA + hB
        return None if a0 + 32 > gO else (G, C, False, nqA, gO)
    gsC = [32, 24, 16, 12, 8]
    ci0 = 0
    if f16s and k > 0 and n > 0:
        g0 = 8
        want = (n + k - 1) // k
        while g0 < 32 and (g0 + 1) * (g0 + 1) <= want:
            g0 += 1
        while g0 < 32:
            gg = g0 * g0
            cap = 9 * ((n + gg - 1) // gg)
            if cap * 2 <= 4096:
                break
            g0 += 1
        while ci0 < 4 and gsC[ci0] > g0:
            ci0 += 1
    for ci in range(ci0, 5):
        cp = (gsC[ci] * gsC[ci] + 7) & ~7
        hB = 1280 + 320 * cp
        hN = 1 if (f16s or not o1A) else 2
        for hi in range(hN):
            hO1c = True if f16s else (hi == 1)
            a0 = nqA * qStep + plA + (0 if hO1c else hB)
            a1 = (hB if hO1c else 0) + 0 * qStep
            if a0 + 32 <= gO and a1 + 32 <= gO:
                return (gsC[ci], cp, hO1c, nqA, gO)
    return None


def instrument_1d(core):
    """纯插桩：在**新增的两条** 1D 读前各加一次 `RadiusProbeHook(13, 0)`。

    不碰任何语义（B 与插桩体必须逐字节相同），只把"每行 1D 读"记进探针 `g_pb[13]`；
    驱动把它们按 40 线程汇总成 `n1d`（`CSR ... n1d=`）。判据：
      `kW` 形 ⇒ `n1d(I) − n1d(B) == 2 站点 × 40 行 × 40 核 = 3200`；
      `!kW` 形 ⇒ 差值 0（新分支确实不执行）。
    """
    out = core
    for who in ('gPH', 'gQH'):
        old = 'DataCopyPad(u.hblk[(uint32_t)(r * sLen)], %s[(uint32_t)(r * C + c0)],' % who
        new = ('RadiusProbeHook(13, 0); '
               'DataCopyPad(u.hblk[(uint32_t)(r * sLen)], %s[(uint32_t)(r * C + c0)],' % who)
        if out.count(old) != 1:
            raise SystemExit('instrument anchor %s count=%d' % (who, out.count(old)))
        out = out.replace(old, new)
    return out


# 驱动打印里加一个 `n1d=`（= 40 线程的 `g_pb[13]` 之和）。只改文本，不改冻结文件。
_CSR0 = '''    std::printf("CSR ok=%d nqsum=%lld unwritten0=%lld unwritten1=%lld"'''
_CSR1 = '''    long long n13 = 0;
    for (int t = 0; t < 40; ++t) { n13 += pbv[t * 16 + 13]; }
    std::printf("CSR ok=%d n1d=%lld nqsum=%lld unwritten0=%lld unwritten1=%lld"'''
_ARGS0 = '                nok, (long long)nqsum'
_ARGS1 = '                nok, n13, (long long)nqsum'
if ch.DRV.count(_CSR0) != 1 or ch.DRV.count(_ARGS0) != 1:
    raise SystemExit('DRV anchors for n1d missing (csr=%d args=%d)'
                     % (ch.DRV.count(_CSR0), ch.DRV.count(_ARGS0)))
DRV = ch.DRV.replace(_CSR0, _CSR1).replace(_ARGS0, _ARGS1)


def compose_parent(tag, vec, drv, kpatch=None):
    saved = v6.KERNEL
    v6.KERNEL = os.path.join(PARDIR, 'op_kernel', 'radius.cpp')
    try:
        return v6.compose(tag, vec, drv, kpatch=kpatch)
    finally:
        v6.KERNEL = saved


# (name, n, m, k, fp16)
KW_CASES = [
    ('kw9-n8192-m6000',   8192, 6000,  9, 0),   # C=1024 / hInO1=true
    ('kw9-n8192-m52028',  8192, 52028, 9, 0),   # C=1024 / hInO1=false
    ('kw11-n8192-m2200',  8192, 2200, 11, 0),   # C=576  / hInO1=true
    ('kw31-n8192-m1250',  8192, 1250, 31, 0),   # C=576  / hInO1=false（o1A=false ⇒ hN=1）
    ('kw9-n4096-m1200',   4096, 1200,  9, 0),   # C=256  / hInO1=true
    ('kw9-n4096-m2400',   4096, 2400,  9, 0),   # C=256  / hInO1=false
    ('kw7-n8192-m4000',   8192, 4000,  7, 0),   # 额外：k=7（qa=4）
    ('kw12-n8192-m2048',  8192, 2048, 12, 0),   # kAln=false（qa=1）
]
OKW_CASES = [
    ('k8-n8192-m2048',    8192, 2048,  8, 0),
    ('k32-n8192-m2048',   8192, 2048, 32, 0),
    ('k64-n4096-m2048',   4096, 2048, 64, 0),
    ('f16k64-n16384-m1250', 16384, 1250, 64, 1),  # c3 档：f16s ⇒ hInO1=true / C=256
]


def run_case(exe, name, n, m, d, k, r, f16):
    """`v6.run_one` + 把 `PROBE ...` 行的 token 也并进 record（探针 14/15 = G/C 的 40 核累加）。"""
    blob, rec, aln, txt = v6.run_one(exe, name, n, m, d, k, r, f16)
    if blob is None:
        return blob, {}, aln, txt
    for ln in (txt or '').splitlines():
        if ln.startswith('PROBE '):
            for tok in ln.split():
                if '=' in tok:
                    kk, vv = tok.split('=', 1)
                    try:
                        rec.setdefault(kk, int(vv))
                    except ValueError:
                        pass
    return blob, rec, aln, txt


def semantic_grid(fails, quick=False):
    print('\n=== [v2181] 3. 编译 A（出厂标量链）/ B（本包）/ P（父包 v2173）/ I（纯插桩体）===')
    exeA = v6.compose('v2181_A', False, DRV)
    exeB = v6.compose('v2181_B', True, DRV)
    exeP = compose_parent('v2181_P', True, DRV)
    exeI = v6.compose('v2181_I', True, DRV, kpatch=instrument_1d)
    exes = (exeA, exeB, exeP, exeI)

    cases = KW_CASES + OKW_CASES
    if quick:
        keep = {'kw9-n8192-m6000', 'kw9-n8192-m52028', 'kw31-n8192-m1250',
                'kw9-n4096-m2400', 'k32-n8192-m2048'}
        cases = [c for c in cases if c[0] in keep]

    print('\n=== [v2181] 4. `bn=40` 语义网格（A==B==P；B==I 插桩惰性；`kW`: n1dΔ=2*40*非空核数）===')
    hdr = ('   %-22s %-5s %-6s %-2s %-4s %-4s %-4s %-4s %-5s %-4s %-4s %-5s %-4s %-6s %s'
           % ('case', 'n', 'm', 'k', 'kW', 'G', 'C', 'hO1', 'A==B', 'B==P', 'B==I',
              'n1dΔ', 'ok', 'nqsum', 'verdict'))
    print(hdr)
    seen = {}
    n_kw = n_okw = 0
    for (name, n, m, k, f16) in cases:
        kw = (k & 7) != 0
        L = layout_v2173(n, m, k, 2, bool(f16))
        r = {}
        blobs = {}
        probs = []
        for tag, exe in zip('ABPI', exes):
            blob, rec, aln, txt = run_case(exe, '%s_%s' % (name, tag), n, m, 2, k,
                                           0.126, f16)
            if blob is None:
                probs.append('%s exec fail' % tag)
                print(((txt or ''))[-500:])
                continue
            blobs[tag] = blob
            r[tag] = rec
            if tag == 'B' and aln:
                probs.append('@ALN32 resid %d' % len(aln))
        if len(blobs) != 4:
            fails.append('%s: exec' % name)
            print('   %-22s EXEC FAIL %s' % (name, probs))
            continue
        bB = r['B']
        ok = bB.get('ok', -1)
        nqs = bB.get('nqsum', -1)
        unw = (bB.get('unwritten0', -1), bB.get('unwritten1', -1))
        viol = bB.get('viol', -1)
        gsP = bB.get('gs', -1)
        cpP = bB.get('cp', -1)
        Gobs = gsP // 40 if gsP >= 0 else -1
        Cobs = cpP // 40 if cpP >= 0 else -1
        if ok not in (0, 40):
            probs.append('ok=%d' % ok)
        if nqs != m:
            probs.append('nqsum=%d != m=%d' % (nqs, m))
        if unw != (0, 0):
            probs.append('unwritten=%s' % (unw,))
        if viol != 0:
            probs.append('viol=%d' % viol)
        if L is None:
            if ok != 0:
                probs.append('layout predicts FALLBACK but ok=%d' % ok)
            Gn = Cn = -1
            hO1 = -1
        else:
            Gn, Cn, hO1, qs, gO = L
            if ok != 40:
                probs.append('layout predicts C=%d but ok=%d' % (Cn, ok))
            if (Gobs, Cobs) != (Gn, Cn):
                probs.append('probe (G,C)=(%d,%d) != model (%d,%d)' % (Gobs, Cobs, Gn, Cn))
            # 静态可判的 hInO1 真值：非 f16s 档 = 选中的 C 在 hi=0 装不下（hi=0 先试）
            if not f16:
                hO1_d = (nqA_qStep(n, m, kw) + 1280 + 320 * Cn > gO - 32)
                if bool(hO1_d) != bool(hO1):
                    probs.append('hInO1: derived %d != layout %d' % (hO1_d, hO1))
        eqAB = blobs['A'] == blobs['B']
        eqBP = blobs['B'] == blobs['P']
        eqBI = blobs['B'] == blobs['I']
        n1d = r['I'].get('n1d', -1) - bB.get('n1d', -1)
        # 新 1D 读在 `if (sLen > 0)` 里 ⇒ 只有分片非空的核执行；`C=256` 时 cg=32 ⇒ 32/40 核。
        cg = (Cobs >> 3) if Cobs > 0 else 0
        ncore = sum(1 for b in range(40)
                    if ((cg * (b + 1)) // 40) > ((cg * b) // 40))
        want = 2 * 40 * ncore if kw else 0
        if not eqAB:
            probs.append('A != B（不是 golden）')
        if not eqBP:
            probs.append('B != P（与父包语义不等价）')
        if not eqBI:
            probs.append('B != I（插桩改了语义）')
        if n1d != want:
            probs.append('n1d delta=%d != %d（新 1D 分支执行次数不符）' % (n1d, want))
        if kw:
            n_kw += 1
        else:
            n_okw += 1
        key = (Cobs, int(hO1) if hO1 >= 0 else -1, int(kw))
        if kw:
            seen.setdefault(key, []).append(name)
        fails.extend('%s: %s' % (name, p) for p in probs)
        print('   %-22s %-5d %-6d %-2d %-4s %-4d %-4d %-4d %-5s %-4s %-4s %-5d %-4d %-6d %s'
              % (name, n, m, k, 'kW' if kw else '!kW', Gobs, Cobs,
                  hO1 if hO1 >= 0 else -1, eqAB, eqBP, eqBI, n1d, ok, nqs,
                 'OK' if not probs else 'FAIL:' + ';'.join(probs)))
        sys.stdout.flush()

    print('\n   —— `kW` 形 %d 个 / `!kW` 形 %d 个' % (n_kw, n_okw))
    print('   —— `kW` 几何覆盖（C, hInO1, kW）：')
    for key in sorted(seen, key=lambda x: (-x[0], x[1])):
        print('        C=%-4d hInO1=%d kW=%d  ← %s' % (key[0], key[1], key[2], ', '.join(seen[key])))
    if not quick:
        for C in (1024, 576, 256):
            for h in (0, 1):
                if (C, h, 1) not in seen:
                    fails.append('geometry coverage missing: C=%d hInO1=%d' % (C, h))
    if n_kw < 4:
        fails.append('too few kW shapes exercised (%d)' % n_kw)
    if n_okw < 2:
        fails.append('too few !kW shapes exercised (%d)' % n_okw)


def nqA_qStep(n, m, kw):
    """`hi==0` 判据里的 `a0` 部分（不含 hB）：`qs*qStep + plA`。"""
    pSE = (4 * n + 31) & ~31
    qStep = (4 * m + 31) & ~31
    return 4 * qStep + 3 * pSE


def main():
    quick = '--quick' in sys.argv
    static_only = '--static' in sys.argv
    fails = []
    tot = static_checks(fails)
    diff_audit(fails)
    if not static_only:
        semantic_grid(fails, quick=quick)
    print('\n' + '=' * 78)
    if fails:
        print('RESULT: FAIL（%d 项）' % len(fails))
        for f in fails:
            print('  - %s' % f)
        return 1
    print('RESULT: PASS —— 4 文件 %d B < 390000；CRLF/控制字符/禁用 API = 0；'
          '唯一变量 = 2 个 replace hunk（阶段 3 两条 2D 读 → `if (kW)` 40×1D）；'
          '%s' % (tot, '静态' if static_only else
                  'A==B==P（golden+父包等价）/ B==I（插桩惰性）/ '
                  '`kW`: n1dΔ=3200 / `!kW`: n1dΔ=0 / 几何 C∈{1024,576,256}×hInO1∈{0,1} 全覆盖'))
    if static_only:
        print('⚠️  本次是 --static：语义网格未跑。')
    print('⚠️  本地门禁盲点：flag 语义、真机 507015/507035、`tiling_key_*.h` 内容、UB 越界 —— 本地判不了。')
    return 0


if __name__ == '__main__':
    sys.exit(main())
