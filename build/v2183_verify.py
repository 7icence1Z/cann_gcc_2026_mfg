# -*- coding: utf-8 -*-
"""`ops/radius/v2183-c6-s3-1d-gated` 门禁：静态红线 + 唯一变量审计 + `bn=40` 语义网格。

血缘：父包 = `ops/radius/v2179-c6-bisect-s3`（T59：阶段 3 之后 `if (kW) { return true; }`）。

唯一变量（`op_kernel/radius.cpp`，相对父包 v2179）= **2 个 replace hunk**：
  阶段 3 里两条 40 行 **2D 跨步** `DataCopyPad(u.hblk, gPH/gQH[c0], {40, sB, gapB, 0, 0})`
  在 `if (kW)` 档换成 **40 次 1D** `DataCopyPad(u.hblk[r*sLen], gPH/gQH[r*C+c0], {1, sB, 0, 0, 0})`；
  `!kW` 档保留父包原 2D 语句、逐字节不动。**T59 闸原样保留**（父包 L4595）。

判据（预登记，见包内 NOTES.md §4）：
  A. 静态：4 文件合计 < 390000 B、CRLF=0、控制字符=0、`currentWorkspace[0] = 0;`、
     禁用 API 0、`(float)(<unsigned>)` 0；**3 个非内核上传文件与父包逐字节相同**；
  B. 唯一变量：与父包内核的差异 = **2 个 replace hunk**，都落在阶段 3 窗口
     （`const bool shHist` 之后、阶段 4 头注释之前）；每个 hunk 的 `else` 分支逐字保留父包 2D 语句；
     `PipeBarrier<PIPE_ALL>()` / `syncAll(` / `RadiusCsrPrefixVec<DD>(` / `{(uint16_t)40u` 计数 ±0；
     `DataCopyPad(` 恰好 +2；T59 闸仍出现 **1** 次且位于第 2 个 hunk 之后、阶段 4 之前；
  C. 语义（hostsim，`bn=40` 判题拓扑）：
     - `!kW` 形：B（本包）== A（出厂标量链 golden）== P（父包 v2179）**逐字节相同**、
       `unwritten=(0,0)`、`ok` 与布局模型一致、`ok==40 ⇒ Σnq == m`、`viol==0`、`@ALN32` 0；
     - `kW` 形：B == P == M（`if (kW)` → `if (true)` 变异体）**逐字节相同**、`unwritten != (0,0)`
       ⇒ 闸**仍恰好在 `kW` 上、阶段 3 之后**生效；且插桩体 I 的 `n1d` 差值
       `== 2 站点 × 40 行 × 非空核数` > 0 ⇒ **1D 分支在闸之前真的执行了**；`!kW` 形 `n1d == 0`。

用法：
  python -X utf8 -B build/v2183_verify.py            # 全跑
  python -X utf8 -B build/v2183_verify.py --static   # 只跑 A/B（不编译、不执行）
  python -X utf8 -B build/v2183_verify.py --quick    # 只跑核心形
"""
import difflib
import hashlib
import importlib.util
import io
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
PKG = 'v2183-c6-s3-1d-gated'
PARENT = 'v2179-c6-bisect-s3'
PKGDIR = os.path.join(ROOT, 'ops', 'radius', PKG)
PARDIR = os.path.join(ROOT, 'ops', 'radius', PARENT)
REL = [('op_kernel', 'radius.cpp'), ('op_kernel', 'radius_tiling.h'),
       ('op_kernel', 'tiling_key_radius.h'), ('op_host', 'radius.cpp')]
PATHS = [os.path.join(PKGDIR, s, n) for (s, n) in REL]
KERNEL, TILH, TKEY, HOST = PATHS[0], PATHS[1], PATHS[2], PATHS[3]
OUTD = os.path.join(ROOT, 'build', 'v2183_verify_out')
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

GATE = 'if (kW) { return true; }'
FORBIDDEN = v6.FORBIDDEN[:-1]
BANNED = [(r'\bPRINTF\s*\(', 'PRINTF('), (r'\bgetenv\s*\(', 'getenv(')]
NEW1 = 'u.hblk[(uint32_t)(r * sLen)]'
PH2D = ('DataCopyPad(u.hblk, gPH[(uint32_t)c0], '
        '{(uint16_t)40u, sB, gapB, 0u, 0u}, padF);')
QH2D = ('DataCopyPad(u.hblk, gQH[(uint32_t)c0], '
        '{(uint16_t)40u, sB, gapB, 0u, 0u}, padF);')

# 两个 hunk 的**完整**文本（父包 1 行 → 本包这些行）。reverse-patch 审计用：
# 把 NEW_PH/NEW_QH 换回 PH2D/QH2D 必须**逐字节**得到父包文件 ⇒ "只动了这两处"。
NEW_PH = '\n'.join([
    '            // [v2183 · 唯一变量] 阶段 3 的 40 行 **2D 跨步** GM->UB 读：`kW`（判题 c6）',
    '            //   换成 40 次 1D `DataCopyPad`；`!kW`（c1-c5/c3）保留原 2D 语句，逐字节不动。',
    '            //   为什么单独立包：T61（`v2181`）已把同一条换成 1D，但那包基于 `v2173`（无 T59 闸）',
    '            //   ⇒ 它跑进阶段 4-6，读数分不清「阶段 3 已修好、4-6 另有第二个 bug」与「阶段 3 仍在崩」。',
    '            //   本包保留 T59 的 `kW` 提前返回闸（就在阶段 3 之后）⇒ c6 读数直接判阶段 3。',
    '            //   语义逐元等价：第 r 行仍进 `u.hblk[r*sLen]`，行长 sB、源行距仍是 C 个 float。',
    '            if (kW) {',
    '                for (int32_t r = 0; r < 40; ++r) {',
    '                    DataCopyPad(u.hblk[(uint32_t)(r * sLen)], gPH[(uint32_t)(r * C + c0)],',
    '                                {1u, sB, 0u, 0u, 0u}, padF);',
    '                }',
    '            } else {',
    '            ' + PH2D,
    '            }',
])
NEW_QH = '\n'.join([
    '            // [v2183] 同上：查询直方图的 40 行 2D 跨步读 -> `kW` 下 40 次 1D（`!kW` 保留原语句）',
    '            if (kW) {',
    '                for (int32_t r = 0; r < 40; ++r) {',
    '                    DataCopyPad(u.hblk[(uint32_t)(r * sLen)], gQH[(uint32_t)(r * C + c0)],',
    '                                {1u, sB, 0u, 0u, 0u}, padF);',
    '                }',
    '            } else {',
    '            ' + QH2D,
    '            }',
])


# ===================================================================================== A
def static_checks(fails):
    print('=== [v2183] 1. 静态红线（4 文件 / CRLF / workspace / 禁用 API）===')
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
    print('   —— 4 个上传文件合计 %d B（红线 < 390000）：%s' % (tot, 'OK' if tot < 390000 else 'FAIL'))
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

    # 3 个非内核上传文件必须与父包逐字节相同
    print('   —— 非内核上传文件与父包 v2179 逐字节相同：')
    for rel in (('op_kernel', 'radius_tiling.h'), ('op_kernel', 'tiling_key_radius.h'),
                ('op_host', 'radius.cpp')):
        a = open(os.path.join(PKGDIR, *rel), 'rb').read()
        b = open(os.path.join(PARDIR, *rel), 'rb').read()
        same = (a == b)
        print('      %-30s %s' % ('/'.join(rel), 'IDENTICAL' if same else 'DIFF'))
        if not same:
            fails.append('/'.join(rel) + ' not byte-identical to parent')

    for must in ('const int32_t qsMin = (int32_t)nqA;',
                 'const bool o1A = (((uint64_t)a.o1 & 31ull) == 0ull);',
                 'const int32_t hN = (f16s || !o1A) ? 1 : 2;',
                 'const uint64_t stB = 0ull;',
                 'if (a.m < (((kAny || !kW)) ? (int64_t)512 : (int64_t)1024)) { return false; }',
                 'if (kAny && (a.m > 163840)) { return false; }',
                 'const bool shHist = (!useHalo) && (C >= 256) && ((C & 7) == 0);'):
        if must not in KSRC:
            fails.append('anchor missing: %s' % must[:60])
    ng = len(re.findall(re.escape(GATE), KSRC))
    print('   —— `%s` 出现 %d 次（须 1，T59 闸必须保留）' % (GATE, ng))
    if ng != 1:
        fails.append('gate count %d != 1' % ng)
    nnew = KSRC.count(NEW1)
    nold = PSRC.count(NEW1)
    print('   —— 1D 目的偏移 `%s` 计数：父包 %d → 本包 %d（须 +2）' % (NEW1, nold, nnew))
    if nnew - nold != 2:
        fails.append('1D dst count delta %+d != +2' % (nnew - nold))
    return tot


# ===================================================================================== B
def diff_audit(fails):
    print('\n=== [v2183] 2. 唯一变量审计（v2183 vs v2179 内核）===')
    a = PSRC.split('\n')
    b = KSRC.split('\n')

    # (1) reverse-patch：把两个新块换回父包单行，必须逐字节还原父包文件
    n_ph = KSRC.count(NEW_PH)
    n_qh = KSRC.count(NEW_QH)
    print('   完整 hunk 文本命中：gPH 块 %d 次 / gQH 块 %d 次（各须 1）' % (n_ph, n_qh))
    if n_ph != 1:
        fails.append('gPH hunk block count %d != 1' % n_ph)
    if n_qh != 1:
        fails.append('gQH hunk block count %d != 1' % n_qh)
    rev = KSRC.replace(NEW_PH, '            ' + PH2D).replace(NEW_QH, '            ' + QH2D)
    same = (rev == PSRC)
    print('   reverse-patch（两个新块换回父包 2D 单行）逐字节还原父包：%s' % ('YES' if same else 'NO'))
    if not same:
        fails.append('reverse patch does not reproduce the parent kernel')

    # (2) 差异块：raw opcodes 会因为 `else` 里保留了父包那行而把一次 insert 拆成几段
    #     （SequenceMatcher 拿它当锚点）⇒ 只报告，判据用 (1) 的 reverse-patch。
    ops = [x for x in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes()
           if x[0] != 'equal']
    print('   差异块（raw，供定位）：%d 段' % len(ops))
    for tag, i1, i2, j1, j2 in ops:
        print('     %s v2179 L%d-%d → v2183 L%d-%d（父 %d 行 → 子 %d 行）'
              % (tag, i1 + 1, i2, j1 + 1, j2, i2 - i1, j2 - j1))

    # (3) 每个 hunk 的 `else` 分支必须逐字保留父包 2D 语句；新块含 40 次 1D 读
    for n, (blk, d2, who) in enumerate(((NEW_PH, PH2D, 'gPH'), (NEW_QH, QH2D, 'gQH'))):
        if d2 not in blk:
            fails.append('hunk%d lost the `else` 2D %s statement' % (n, who))
        for need in ('if (kW) {', 'for (int32_t r = 0; r < 40; ++r)',
                     'u.hblk[(uint32_t)(r * sLen)]',
                     '%s[(uint32_t)(r * C + c0)]' % who,
                     '{1u, sB, 0u, 0u, 0u}'):
            if need not in blk:
                fails.append('hunk%d lacks %r' % (n, need))

    # (4) 计数不变式
    for pat, want in ((r'PipeBarrier<PIPE_ALL>\(\)', 0), (r'syncAll\(', 0),
                      (r'RadiusCsrPrefixVec<DD>\(', 0), (r'\{\(uint16_t\)40u', 0),
                      (r'RPAD', 0)):
        d = len(re.findall(pat, KSRC)) - len(re.findall(pat, PSRC))
        print('   相对父包 `%s` %+d（期望 %+d）' % (pat, d, want))
        if d != want:
            fails.append('count changed: %s %+d != %+d' % (pat, d, want))
    d = len(re.findall(r'DataCopyPad\(', KSRC)) - len(re.findall(r'DataCopyPad\(', PSRC))
    print('   相对父包 `DataCopyPad(` %+d（期望 +2：两条新 1D 语句）' % d)
    if d != 2:
        fails.append('DataCopyPad( delta %+d != +2' % d)

    # (5) 位置：两个 hunk 落在阶段 3 窗口；T59 闸在两者之后、阶段 4 之前
    i3 = next(i for i, ln in enumerate(b) if 'const bool shHist' in ln)
    i4 = next(i for i, ln in enumerate(b) if '阶段 4：点重排' in ln)
    spans = []
    for n, blk in enumerate((NEW_PH, NEW_QH)):
        j1 = next(i for i in range(len(b)) if '\n'.join(b[i:i + blk.count('\n') + 1]) == blk)
        j2 = j1 + blk.count('\n') + 1
        spans.append(j2)
        okpos = (i3 < j1 and j2 < i4)
        print('   hunk%d v2183 L%d-%d 落在阶段 3 窗口 L%d-%d：%s'
              % (n, j1 + 1, j2, i3 + 1, i4, 'OK' if okpos else 'BAD'))
        if not okpos:
            fails.append('hunk L%d not inside stage 3' % (j1 + 1))
    i_gate = next(i for i, ln in enumerate(b) if GATE in ln)
    okpos = (max(spans) <= i_gate < i4)
    print('   行序：两个 hunk 末 L%d < T59 闸 L%d < 阶段 4 头 L%d ⇒ %s'
          % (max(spans), i_gate + 1, i4 + 1, 'OK' if okpos else 'BAD'))
    if not okpos:
        fails.append('gate not after stage-3 hunks / before stage 4')


# ===================================================================================== C
def mutant_gate(core):
    """变异体：无条件提前返回（给 `kW` 形的"什么都没写"取参照值）。"""
    if core.count(GATE) != 1:
        raise SystemExit('mutant anchor count=%d' % core.count(GATE))
    return core.replace(GATE, 'if (true) { return true; }')


def instrument_1d(core):
    """纯插桩：在**新增的两条** 1D 读前各加一次 `RadiusProbeHook(13, 0)`。

    不碰任何语义（B 与 I 必须逐字节相同），只把"每行 1D 读"记进探针 `g_pb[13]`。
    判据：`kW` 形 `n1d(I) − n1d(B) == 2 站点 × 40 行 × 非空核数`；`!kW` 形差 0。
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


GSC = [32, 24, 16, 12, 8]
PCAP = 4096


def _a32(x):
    return (x + 31) & ~31


def layout_local(n, m, k, fp16=False):
    """**镜像内核源码** L4105-4157 的布局搜索（DD=2 分支）。

    ⚠️ 为什么不直接用 `build/v2166_verify.py::layout_model`：它的 `qsMin` 是
    `0 if (kW and o1A) else nqA`（即 **[v2166] 之前**的口径），而本包内核 L4146 已固定
    `qsMin = nqA`（查询面一律留 o0，否则会被阶段 5 的 o1 行写踩掉）。
    差别在 `kW` 档会允许 `qs < 4` 的假解，把 `hInO1` 压成 false ⇒ 用它验 `kW` 几何等于验错模型。
    """
    kW = (k & 7) != 0
    kAln = (k & 3) != 0
    qa = 1 if not kAln else (2 if (k & 1) == 0 else 4)
    if (m + 39) // 40 + qa - 1 > PCAP:
        return None
    pSE = _a32(4 * n)
    pHB = _a32(2 * n)
    qStep = _a32(4 * m)
    npA, nqA = 3, 4
    o1A = ((m * k) % 4) == 0
    f16s = fp16 and not kW
    gO = m * k * 8
    plA = (2 * pHB + pSE) if f16s else (npA * pSE)
    ci0 = 0
    if f16s and k > 0 and n > 0:
        g0, want = 8, (n + k - 1) // k
        while g0 < 32 and (g0 + 1) * (g0 + 1) <= want:
            g0 += 1
        while g0 < 32:
            gg = g0 * g0
            if 9 * ((n + gg - 1) // gg) * 2 <= PCAP:
                break
            g0 += 1
        while ci0 < 4 and GSC[ci0] > g0:
            ci0 += 1
    for ci in range(ci0, 5):
        cp = (GSC[ci] * GSC[ci] + 7) & ~7
        hB = 40 * 8 * 4 + 2 * 40 * cp * 4
        hN = 1 if (f16s or not o1A) else 2
        for hi in range(hN):
            hO1c = True if f16s else (hi == 1)
            a0 = nqA * qStep + plA + (0 if hO1c else hB)
            a1 = (hB if hO1c else 0)
            if a0 + 32 <= gO and a1 + 32 <= gO:
                return dict(G=GSC[ci], C=cp, hInO1=bool(hO1c), o1A=o1A, gO=gO)
    return None


# (name, n, m, k, fp16)
#   `kW` 档按**本包本地模型**（镜像内核 L4105-4157）选形，覆盖 C ∈ {1024,576,256} × hInO1 ∈ {0,1}；
#   前 6 格是"一格一个 (C,hInO1)"，后 4 格是 n=8192 的 c6 同族几何（含 m=52028 的大 m 形）。
KW_CASES = [
    ('kw9-n4096-m4600-c1024o1',  4096, 4600,  9, 0),   # C=1024 hInO1=true
    ('kw9-n4096-m6800-c1024o0',  4096, 6800,  9, 0),   # C=1024 hInO1=false
    ('kw9-n4096-m2600-c576o1',   4096, 2600,  9, 0),   # C=576  hInO1=true
    ('kw9-n4096-m4200-c576o0',   4096, 4200,  9, 0),   # C=576  hInO1=false
    ('kw9-n4096-m1200-c256o1',   4096, 1200,  9, 0),   # C=256  hInO1=true
    ('kw9-n4096-m2400-c256o0',   4096, 2400,  9, 0),   # C=256  hInO1=false
    ('kw0-n8192-m52028',         8192, 52028, 9, 0),   # c6 同族大 m
    ('kw11-n8192-m2200',         8192, 2200, 11, 0),
    ('kw31-n8192-m1250',         8192, 1250, 31, 0),
    ('kw12-n8192-m2048',         8192, 2048, 12, 0),   # kAln=false（qa=1）
]
OKW_CASES = [
    ('k8-n8192-m2048',      8192, 2048,  8, 0),   # 容量闸回退形（ok=0，走标量链）
    ('k32-n8192-m2048',     8192, 2048, 32, 0),
    ('k64-n4096-m2048',     4096, 2048, 64, 0),
    ('f16k64-n16384-m1250', 16384, 1250, 64, 1),  # c3 档：f16s ⇒ hInO1=true / C=256
]


def semantic_grid(fails, quick=False):
    print('\n=== [v2183] 3. 编译 A（出厂标量链）/ B（本包）/ P（父包 v2179）/ '
          'I（纯插桩体）/ M（无条件闸变异体）===')
    exeA = v6.compose('v2183_A', False, DRV)
    exeB = v6.compose('v2183_B', True, DRV)
    exeP = compose_parent('v2183_P', True, DRV)
    exeI = v6.compose('v2183_I', True, DRV, kpatch=instrument_1d)
    exeM = v6.compose('v2183_M', True, DRV, kpatch=mutant_gate)
    exes = (exeA, exeB, exeP, exeI, exeM)

    cases = KW_CASES + OKW_CASES
    if quick:
        keep = {'kw9-n4096-m4600-c1024o1', 'kw9-n4096-m2600-c576o1',
                'kw9-n4096-m2400-c256o0', 'k32-n8192-m2048', 'k8-n8192-m2048'}
        cases = [c for c in cases if c[0] in keep]

    print('\n=== [v2183] 4. `bn=40` 语义网格（`!kW`: A==B==P / `kW`: B==P==M + n1dΔ>0）===')
    print('   ⚠️ `C` / `hO1` 列来自 `layout_local()`（镜像内核 L4105-4157），'
          '**不用** `v2166.layout_model`：后者 `qsMin` 是 v2166 前口径，`kW` 档 `hInO1` 会是假值。')
    print('   %-22s %-5s %-6s %-2s %-4s %-4s %-4s %-5s %-5s %-5s %-5s %-6s %-4s %-6s %s'
          % ('case', 'n', 'm', 'k', 'kW', 'C', 'hO1', 'A==B', 'B==P', 'B==M', 'B==I',
             'n1dΔ', 'ok', 'nqsum', 'verdict'))
    seen = {}
    n_kw = n_okw = 0
    for (name, n, m, k, f16) in cases:
        kw = (k & 7) != 0
        L = layout_local(n, m, k, bool(f16))
        blobs, r, probs = {}, {}, []
        for tag, exe in zip('ABPIM', exes):
            blob, rec, aln, txt = v6.run_one(exe, '%s_%s' % (name, tag), n, m, 2, k,
                                             0.126, f16)
            if blob is None:
                probs.append('%s exec fail' % tag)
                print(((txt or ''))[-500:])
                continue
            blobs[tag] = blob
            r[tag] = rec
            if tag == 'B' and aln:
                probs.append('@ALN32 resid %d' % len(aln))
        if len(blobs) != 5:
            fails.append('%s: exec' % name)
            print('   %-22s EXEC FAIL %s' % (name, probs))
            continue
        bB = r['B']
        ok = bB.get('ok', -1)
        nqs = bB.get('nqsum', -1)
        unw = (bB.get('unwritten0', -1), bB.get('unwritten1', -1))
        viol = bB.get('viol', -1)
        Gn, Cn, hO1 = ((L['G'], L['C'], int(L['hInO1'])) if L is not None else (-1, -1, -1))
        if ok not in (0, 40):
            probs.append('ok=%d' % ok)
        if nqs != m:
            probs.append('nqsum=%d != m=%d' % (nqs, m))
        if viol != 0:
            probs.append('viol=%d' % viol)
        if L is None and ok != 0:
            probs.append('model=FALLBACK but ok=%d' % ok)
        if L is not None and ok != 40:
            probs.append('model C=%d but ok=%d' % (Cn, ok))
        eqAB = (blobs['A'] == blobs['B'])
        eqBP = (blobs['B'] == blobs['P'])
        eqBM = (blobs['B'] == blobs['M'])
        eqBI = (blobs['B'] == blobs['I'])
        n1d = r['I'].get('n1d', -1) - bB.get('n1d', -1)
        cg = (Cn >> 3) if Cn > 0 else 0
        ncore = sum(1 for b in range(40)
                    if ((cg * (b + 1)) // 40) > ((cg * b) // 40))
        want = 2 * 40 * ncore if kw else 0
        if not eqBP:
            probs.append('B != P（与父包语义不等价）')
        if not eqBI:
            probs.append('B != I（插桩改了语义）')
        if n1d != want:
            probs.append('n1d delta=%d != %d' % (n1d, want))
        if kw:
            n_kw += 1
            if not eqBM:
                probs.append('kW: B != M（闸没生效）')
            if unw == (0, 0):
                probs.append('kW: unwritten=(0,0) ⇒ 闸未在阶段 3 之后提前返回')
            if want <= 0:
                probs.append('kW: 1D 分支未执行（want=0）')
            seen.setdefault((Cn, int(hO1), 1), []).append(name)
        else:
            n_okw += 1
            if not eqAB:
                probs.append('!kW: A != B（不是 golden）')
            if unw != (0, 0):
                probs.append('!kW: unwritten=%s' % (unw,))
        fails.extend('%s: %s' % (name, p) for p in probs)
        print('   %-22s %-5d %-6d %-2d %-4s %-4d %-4d %-5s %-5s %-5s %-5s %-6d %-4d %-6d %s'
              % (name, n, m, k, 'kW' if kw else '!kW', Cn,
                  hO1 if L is not None else -1, eqAB, eqBP, eqBM, eqBI, n1d, ok, nqs,
                 'OK' if not probs else 'FAIL:' + ';'.join(probs)))
        sys.stdout.flush()

    print('\n   —— `kW` 形 %d 个（闸生效 + 1D 真执行）/ `!kW` 形 %d 个（逐字节 golden）'
          % (n_kw, n_okw))
    if not quick:
        print('   —— `kW` 几何覆盖（C, hInO1）：')
        for key in sorted(seen, key=lambda x: (-x[0], x[1])):
            print('        C=%-4d hInO1=%d  ← %s' % (key[0], key[1], ', '.join(seen[key])))
        for C in (1024, 576, 256):
            for h in (0, 1):
                if (C, h, 1) not in seen:
                    fails.append('geometry coverage missing: C=%d hInO1=%d' % (C, h))
    if n_kw < 4:
        fails.append('too few kW shapes exercised (%d)' % n_kw)
    if n_okw < 2:
        fails.append('too few !kW shapes exercised (%d)' % n_okw)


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
          '非内核 3 文件与父包逐字节相同；唯一变量 = 2 个 replace hunk（阶段 3 两条 2D 读 → '
          '`if (kW)` 40×1D）且 T59 闸保留；%s'
          % (tot, '静态' if static_only else
             '`!kW`: A==B==P / `kW`: B==P==M + n1dΔ>0 / 几何 C∈{1024,576,256}×hInO1∈{0,1} 全覆盖'))
    if static_only:
        print('⚠️  本次是 --static：语义网格未跑。')
    print('⚠️  本地门禁盲点：flag 语义、真机 507015/507035、`tiling_key_*.h` 内容、UB 越界 —— 本地判不了。')
    return 0


if __name__ == '__main__':
    sys.exit(main())
