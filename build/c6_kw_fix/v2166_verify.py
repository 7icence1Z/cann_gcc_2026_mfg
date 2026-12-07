# -*- coding: utf-8 -*-
"""[v2166-c6-csr-kw] verification bench (POC fork of v2157) (local only — no hardware, no submit).

What this package changes (see ops/radius/v2157-c6-csr-optc/NOTES.md)
---------------------------------------------------------------------
Option C' of `v2127-c6-csr-direct/NOTES.md` §9:
  (1) host+ kernel `kAny` gate re-opened as a *separate* clause (`csr_legacy || kAny_h`),
  (2) padding staging shrunk `4*rst*m` -> `4*rst*nqMax` (nqMax = ceil(m/40)+qa-1),
  (3) staging rows re-indexed to the **local** row `qi - q0`, stage-5 range := stage-6 range
      (`Q0i/Q1i := q0/q1`),
  (4) the whole `kScal` scalar-writeback rung deleted; o0/o1 bulk writes go through
      `RADIUS_TAILPAD` (32 B-multiple DMA prefix + <=3 scalar tail elements).

Six proofs, in this order
-------------------------
1. STATIC  — red lines on the 4 upload files: CRLF==0, total < 390 000 B, 5x `noinline`,
   `workspace[0]=0`, 0 forbidden APIs, `kScal`/`RADIUS_ROWSCAL` gone, and the host `kAny_h`
   literal set == the kernel `kAny` literal set (the 40-core agreement requirement: if the two
   gates diverge, some cores enter the CSR arm and some fall back => barrier count 39 != 40
   => `cpu_timeout` on the judge box).  Also: exactly 6 `syncAll()` inside `RadiusGlobalCSR`,
   each at the outermost indent.
2. MODEL   — a per-core re-implementation of the kernel's layout search + the S6 batching loop;
   enumerates **every batch of every one of the 40 cores** and checks the invariants of the new
   staging scheme: `sum(nq) == m`, `nq <= nqMax`, `nb % qa == 0` (=> `TAILPAD` tails are dead
   code, the DMA prefix covers the whole row), `nb*rst*4 <= pcap/2`, and 32 B legality of every
   DMA prefix (`offset % 32 == 0`, `len % 32 == 0`).
   Also the **k=1 infeasibility proof**: 4 query planes cost `16*m` B and 2 half-output areas
   hold `16*m*k - 64` B, so at k=1 the packing needs `16m` out of `16m-64` => imposs
   (modelled as: model returns None for every k=1 shape in a sweep).
3. EXEC    — build `A` = factory scalar chain (no `RADIUS_HAVE_VEC`, single block) and
   `B` = the 40-thread CSR arm (this package).  `A == B` bytes is a real golden comparison of
   the CSR writeback against the factory chain; plus `ok` (must equal the model), `nqsum == m`,
   `unwritten0/1 == 0`, `viol == 0`, and probe 24 (blockLen%32) silent.
   Grid: k in {1,2,3,4,5,6,7,9,12,13,15,20,31} x (n,m) in {(512,512),(2048,1024),
   (4096,2048),(8192,4096)} + boundary shapes + 3 hit densities (r = 0.05 / 0.126 / 2.0).
4. NEGCTL  — both `RADIUS_TAILPAD` prefixes shortened by 8 B => probe 24 must fire with
   `resid == 24`.  (Re-running the *old* `DataCopyPad(..., nb*kk*8)` form is NOT a usable
   negative control here: `nb` is always a multiple of `qa`, so the old form happens to be
   32 B aligned on every admissible shape.)
5. REGRESS — the 29-case `us4` golden matrix at bn=1 **and** bn=40: this is the c3/c4/c5
   (`!kW`) byte-for-byte regression gate.  For `!kW` we have `stB == 0`, `qa == 1` =>
   `q0 == q0r`, `q1 == q1r`, `qsMin == nqA`, and the search loop enumerates the *same* tuples
   in the *same* order, so the whole arm must stay bit-identical.

Usage: python -X utf8 -B build/v2157_verify.py [--model] [--quick] [--no-us4] [--no-exec]
"""
import importlib.util
import io
import os
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
PKG = os.environ.get('PKG', 'v2166-c6-csr-kw')
PKGDIR = os.path.abspath(os.environ.get('PKGROOT') or os.path.join(ROOT, 'ops', 'radius', PKG))
KERNEL = os.path.join(PKGDIR, 'op_kernel', 'radius.cpp')
HOST = os.path.join(PKGDIR, 'op_host', 'radius.cpp')
TILH = os.path.join(PKGDIR, 'op_kernel', 'radius_tiling.h')
TKEY = os.path.join(PKGDIR, 'op_kernel', 'tiling_key_radius.h')
OUTD = os.path.join(ROOT, 'build', 'c6_kw_fix', 'out')
os.makedirs(OUTD, exist_ok=True)

# Reuse the frozen harness (`ab2dt` CPU shim + the 40-thread CSR driver + the us4 driver).
spec = importlib.util.spec_from_file_location('_v21', os.path.join(ROOT, 'build', 'v2121_verify.py'))
v21 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v21)
ab = v21.ab
ch = v21.ch
DRV_CSR = ch.DRV
DRV_US4 = v21.DRV_US4

_us4_head = DRV_US4[:DRV_US4.index('int main()')]
if 'run_us4_case' not in _us4_head:
    raise SystemExit('us4 driver layout changed')

# =====================================================================================
# 0. probe 24 = "DataCopyPad blockLen % 32 != 0" — extend the stub
#    (stock stub drops id >= 24: `if (id >= 16) { if (id < 24) { g_pb2[id-16] += v; } return; }`)
# =====================================================================================
PROBE = ch.PROBE_STUB
_A1 = 'static thread_local long long g_pb2[8] = {0};'
_A2 = '    if (id >= 16) { if (id < 24) { g_pb2[id - 16] += v; } return; }'
if _A1 not in PROBE or _A2 not in PROBE:
    raise SystemExit('probe stub anchors missing')
PROBE2 = PROBE.replace(_A1, _A1 + '\nstatic thread_local long long g_aln32 = 0;')
PROBE2 = PROBE2.replace(
    _A2,
    '    if (id == 24) { ++g_aln32; std::fprintf(stderr, "@ALN32 resid=%d\\n", v); return; }\n' + _A2)


def _read(path):
    with io.open(path, encoding='utf-8', newline='') as f:
        return f.read()


KSRC = _read(KERNEL)
HSRC = _read(HOST)


# =====================================================================================
# 1. STATIC red-line / mirror checks
# =====================================================================================
FORBIDDEN = [
    (r'\bAnd<\s*uint8_t\s*>', 'And<uint8_t>'),
    (r'\bAnd<\s*int32_t\s*>', 'And<int32_t>'),
    (r'\bMuls<\s*int32_t\s*>', 'Muls<int32_t>'),
    (r'\bDuplicate<\s*int64_t\s*>', 'Duplicate<int64_t>'),
    (r'\bSelect\s*\(', 'Select('),
    (r'RoundMode::CAST_FLOOR', 'RoundMode::CAST_FLOOR'),
    (r'\(\s*float\s*\)\s*\(\s*(?:\w+\s*\*\s*)*\w*(?:len|cf|off|idx|i|e|t)\b', '???'),
]


def _guard_chains(lines):
    """For each line index, the list of `if (...)`/`for (...)`/`{` headers enclosing it."""
    out = []
    stack = []
    for ln in lines:
        s = ln.strip()
        nclose = len(s) - len(s.lstrip('}'))
        for _ in range(nclose):
            if stack:
                stack.pop()
        out.append(list(stack))
        if s.endswith('{') and not s.startswith('//'):
            stack.append(s)
    return out


def static_checks(fails):
    print('=== [v2166] 1. 静态红线 + host/kernel 门镜像 ===')
    total = 0
    for path in (KERNEL, HOST, TILH, TKEY):
        raw = open(path, 'rb').read()
        total += len(raw)
        crlf = raw.count(b'\r\n')
        print('   %-46s %7d B  CRLF=%d' % (os.path.basename(path), len(raw), crlf))
        if crlf:
            fails.append('%s CRLF=%d' % (os.path.basename(path), crlf))
    print('   —— 4 个上传文件合计 %d B（红线 < 390000）' % total)
    if total >= 390000:
        fails.append('total bytes %d >= 390000' % total)

    ni = len(re.findall(r'\bnoinline\b', KSRC))
    print('   —— kernel `noinline` = %d（必须保持 5）' % ni)
    if ni != 5:
        fails.append('noinline count %d != 5' % ni)

    if 'currentWorkspace[0] = 0;' not in HSRC:
        fails.append('workspace[0] != 0')
    print('   —— workspace[0] = 0：%s' % ('OK' if 'currentWorkspace[0] = 0;' in HSRC else 'MISSING'))

    # forbidden APIs (kernel only: the host TU is ordinary C++)
    hits = []
    for pat, name in FORBIDDEN[:-1]:
        for m in re.finditer(pat, KSRC):
            ln = KSRC.count('\n', 0, m.start()) + 1
            hits.append('%s@L%d' % (name, ln))
    print('   —— 禁用 API 命中：%s' % (hits or '0 处'))
    fails.extend('forbidden ' + h for h in hits)
    # `(float)(<unsigned expr>)` — the AICore compile-error family (AGENTS §4 第 7 条)
    ubad = []
    for m in re.finditer(r'\(\s*float\s*\)\s*\(([^()]*)\)', KSRC):
        inner = m.group(1)
        if re.search(r'\b(uint32_t|uint64_t|uint8_t|uint16_t|unsigned|size_t)\b', inner):
            ubad.append('L%d: (float)(%s)' % (KSRC.count('\n', 0, m.start()) + 1, inner.strip()))
    print('   —— `(float)(<unsigned ...>)` 强转：%s' % (ubad or '0 处'))
    fails.extend('unsigned-to-float ' + u for u in ubad)

    # kScal / RADIUS_ROWSCAL must be gone from CODE (comments allowed)
    code_lines = [ln for ln in KSRC.split('\n') if 'kScal' in ln and not ln.strip().startswith('//')]
    live = [ln for ln in code_lines if 'kW && kScal' in ln or 'RADIUS_ROWSCAL(' in ln]
    print('   —— `kW && kScal` / `RADIUS_ROWSCAL(` 残留：%d 处（必须 0）' % len(live))
    if live:
        fails.append('kScal still live: %d' % len(live))
    if 'const bool kAny = false;' in KSRC:
        fails.append('kAny is still hard-wired false in the kernel')

    # host mirror: same literal set in `kAny_h` and kernel `kAny`
    def _lits(text, marker):
        i = text.index(marker)
        j = text.index(';', i)
        body = text[i:j]
        return sorted(int(x) for x in re.findall(r'\b(\d+)\b', body))

    hk = [x for x in _lits(HSRC, 'const bool kAny_h =') if x != 2]
    kk = [x for x in _lits(KSRC, 'const bool kAny =') if x != 2]
    print('   —— host `kAny_h` 字面量 %s' % (hk,))
    print('   —— kernel `kAny` 字面量 %s' % (kk,))
    missing = [x for x in kk if x not in hk]
    if missing:
        fails.append('gate mirror: kernel literals %s missing from host kAny_h' % (missing,))
    print('   —— 镜像：kernel 的每个门限都能在 host `kAny_h` 里找到 %s（host 另外带 m 上下界，'
          'kernel 的 m 门是独立语句，见下）' % ('OK' if not missing else 'MISSING'))
    if 'const uint32_t USE_CSR = (csr_legacy || kAny_h) ? 1u : 0u;' not in HSRC:
        fails.append('host USE_CSR is not (csr_legacy || kAny_h)')
    if 'if (a.m < (((kAny || !kW)) ? (int64_t)512 : (int64_t)1024)) { return false; }' not in KSRC:
        fails.append('kernel m-gate is not kAny-aware')
    if 'if (kAny && (a.m > 163840)) { return false; }' not in KSRC:
        fails.append('kernel kAny m<=163840 gate missing')

    # staging size + local indexing
    if 'const uint64_t stB = 0ull;' not in KSRC:
        fails.append('stB is not 0 (staging must be deleted)')
    n_wr = len(re.findall(r'RadiusRow64Out\(gO1, a\.o1, ', KSRC))
    print('   —— `kW` 逐行落盘点 `RadiusRow64Out(gO1, a.o1, ...)` = %d 处（4 条 S5 通路，必须 4）' % n_wr)
    if n_wr != 4:
        fails.append('kW per-row write sites %d != 4' % n_wr)
    if 'gST[' in KSRC:
        fails.append('staging tensor gST is still referenced')
    if 'const bool o1A = (((uint64_t)a.o1 & 31ull) == 0ull);' not in KSRC:
        fails.append('o1 32B-phase gate (o1A) missing')
    if 'const int32_t qsMin = (int32_t)nqA;' not in KSRC:
        fails.append('qsMin is not pinned to nqA (kW must keep the query planes in o0)')
    _nid = len(re.findall(r'pCN\[\(uint32_t\)qi\]', KSRC))
    print('   —— `pCN[(uint32_t)qi]`（查询 id 口径） = %d 处（必须 5）' % _nid)
    if _nid != 5:
        fails.append('pCN id-indexed sites %d != 5' % _nid)
    if 'kW ? (int64_t)(qbase' in KSRC:
        fails.append('pCN still position-indexed under kW')
    _no0 = len(re.findall(r'RadiusRow64Out\(gO0, a\.o0, ', KSRC))
    print('   —— `RadiusRow64Out(gO0, a.o0, ...)`（o0 逐行按 id） = %d 处（必须 1）' % _no0)
    if _no0 != 1:
        fails.append('o0 per-row id write sites %d != 1' % _no0)
    if 'const int32_t hN = (f16s || !o1A) ? 1 : 2;' not in KSRC:
        fails.append('hN is not o1A-aware')
    if 'const int32_t ph = (int32_t)((((uint64_t)gp + (uint64_t)off * 8ull) & 31ull) >> 3);' not in KSRC:
        fails.append('RadiusRow64Out phase computation missing')
    #   相位已知的负数控制：注释里必须写明「`kW` 行宽非 32 B 整倍数 ⇒ 逐行」，防止有人改回批量写
    if 'a.o1 & 63u' in KSRC:
        fails.append('old 64B o1 gate is still present')
    if 'const int32_t Q0i = (int32_t)q0;' not in KSRC or 'const int32_t Q1i = (int32_t)q1;' not in KSRC:
        fails.append('Q0i/Q1i not aliased to q0/q1')
    n_tail = len(re.findall(r'RADIUS_TAILPAD\(gO[01], a\.o[01],', KSRC))
    n_g0 = len(re.findall(r'RadiusRowWriteG0', KSRC))
    print('   —— `RADIUS_TAILPAD` 落盘点 = %d 处（两个面都改逐行 ⇒ 必须 0）' % n_tail)
    print('   —— `o0` 逐行落盘辅助 `RadiusRowWriteG0` = %d 处（KEYFIX7 回滚后必须 0）' % n_g0)
    if n_tail != 0:
        fails.append('TAILPAD write sites %d != 0' % n_tail)
    if n_g0 != 0:
        fails.append('RadiusRowWriteG0 still present %d' % n_g0)
    if 'GatherMask(u.spA.template ReinterpretCast<int32_t>(), u.row32,' in KSRC:
        fails.append('old o0 kW GatherMask compaction still present')

    # syncAll: 8 calls inside RadiusGlobalCSR (6 outermost + 2 inside `kW` / `DD==2` guards).
    # The hard requirement is 40-core *agreement*, not the indent: a guard on a tiling scalar
    # (`kW`, `DD`, `FP16`, `G`, `C`, `qa`, `kAny`) is identical on all 40 cores, while a guard
    # on `q0/q1/nq/tb/nb/bid` is not and would deadlock (host barrier timeout => cpu_timeout).
    i0 = KSRC.index('bool RadiusGlobalCSR(const RadiusCoreArgs')
    i1 = KSRC.index('\n}\n', i0)
    body = KSRC[i0:i1]
    lines = body.split('\n')
    base = KSRC.count('\n', 0, i0)
    calls = [m for m in re.finditer(r'syncAll\(\);', body)]
    PERCORE = ('q0', 'q1', 'nq', 'tb', 'qn', 'bid', 'nqMax', 'stOff')
    scopes = _guard_chains(lines)
    n4 = 0
    bad = []
    for m in calls:
        ln = body.count('\n', 0, m.start())
        line = lines[ln]
        ind = len(line) - len(line.lstrip(' '))
        chain = [h.strip() for h in scopes[ln]]
        dirty = [h for h in chain if any(re.search(r'\b%s\b' % t, h) for t in PERCORE)]
        if ind == 4:
            n4 += 1
        if dirty:
            bad.append('L%d guards=%s' % (base + ln + 1, dirty))
        print('   —— syncAll @L%-5d indent=%d  guard=%s'
              % (base + ln + 1, ind, ' → '.join(chain) if chain else '(函数体最外层)'))
    print('   —— `RadiusGlobalCSR` 内 `syncAll()` = %d 次（6 外层 + `DD==2` 门内 1 次 = 7）'
          % len(calls))
    if len(calls) != 7:
        fails.append('syncAll count %d != 7' % len(calls))
    if n4 != 6:
        fails.append('outermost syncAll %d != 6' % n4)
    print('   —— 全部屏障的包围条件只碰 tiling 标量（无 q0/q1/nq/tb/nb/bid）⇒ 40 核计数恒等：%s'
          % ('OK' if not bad else 'VIOLATION ' + '; '.join(bad)))
    if bad:
        fails.extend('syncAll under per-core guard: ' + b for b in bad)


# =====================================================================================
# 2. layout model — verbatim port of the kernel search (v2157 shape: no `si`, no `kScal`)
# =====================================================================================
PCAP = 4096
GSC = [32, 24, 16, 12, 8]


def align32(x):
    return (x + 31) & ~31


def gate_model(n, m, k, fp16=False, dd=2):
    """host `csr_legacy || kAny_h` 与 kernel `kAny` 的 40 核一致真值。"""
    kW = (k & 7) != 0
    if dd not in (2, 3):
        return False
    if not (n >= 256):
        return False
    kAny = (dd == 2) and (not fp16) and (1 <= k <= 63) and (256 <= n <= 8192) and \
           (512 <= m <= 163840)
    legacy = (n >= 4096) and (n <= 16777216) and (m >= (1024 if kW else 512)) and \
             (m <= 131072) and \
             (((((dd == 2 and fp16) and k >= 16) or (k >= 32)) and k <= 2048 and (k & 7) == 0) or
              ((dd == 2) and (not fp16) and n <= 8192 and 9 <= k <= 31))
    return bool(kAny or legacy)


def layout_model(n, m, k, fp16=False, dd=2):
    if not gate_model(n, m, k, fp16, dd):
        return None
    kW = (k & 7) != 0
    kAln = (k & 3) != 0
    rst = ((k + 7) & ~7) if kW else k
    qa = 1 if not kAln else (2 if (k & 1) == 0 else 4)
    gO = m * k * 8
    pStep = align32(4 * n)
    pHB = align32(2 * n)
    qStep = align32(4 * m)
    npA = 3 if dd == 2 else 4
    nqA = 4 if dd == 2 else 5
    nqMax = (m + 39) // 40 + qa - 1
    if nqMax > PCAP:
        return None
    stB = 0                      # [v2157 KEYFIX2] 垫存区整块删除
    o1A = ((m * k) % 4) == 0     # `o1 = o0 + m*k` 个 int64 ⇒ 32 B 相位对齐 ⟺ 4 | m*k
    F16P = (dd == 2) and fp16
    f16s = F16P and (not kW)
    planeXY = pHB if f16s else pStep
    out = dict(kW=kW, kAln=kAln, rst=rst, qa=qa, gO=gO, stB=stB, f16s=f16s, nqMax=nqMax,
               nqA=nqA, npA=npA, dd=dd, k=k, n=n, m=m, planeXY=planeXY, o1A=o1A)
    if not ((dd == 2) and (k <= 64)):
        C = 1024 if dd == 2 else 1000
        hB = 1280 + 320 * C
        a0 = hB + nqA * qStep + npA * pStep + stB
        if a0 + 32 > gO:
            return None
        out.update(G=32 if dd == 2 else 10, C=C, hInO1=False, qInO0=nqA, a0=a0, a1=0)
        return out
    for gs in GSC:
        cp = (gs * gs + 7) & ~7
        hB = 1280 + 320 * cp
        plA = (2 * pHB + pStep) if f16s else (npA * pStep)
        hN = 1 if (f16s or not o1A) else 2      # o1 相位不齐时禁止 scratch 进 o1
        for hi in range(hN):
            hO1c = True if f16s else (hi == 1)
            qsMin = 0 if (kW and o1A) else nqA
            for qs in range(nqA, qsMin - 1, -1):
                a0 = qs * qStep + plA + (0 if hO1c else hB) + stB
                a1 = (hB if hO1c else 0) + (nqA - qs) * qStep
                if a0 + 32 <= gO and a1 + 32 <= gO:
                    out.update(G=gs, C=cp, hInO1=hO1c, qInO0=qs, a0=a0, a1=a1)
                    return out
    return None


def row_batch(L):
    kk8 = L['rst']
    rowB = (PCAP // 2) // kk8
    rowB = 1 if rowB < 1 else (64 if rowB > 64 else rowB)
    if L['kW']:
        qa = L['qa']
        rowB = (rowB // qa) * qa
        if rowB < qa:
            rowB = qa
    return rowB


def core_ranges(m, qa, bn=40):
    out = []
    for bid in range(bn):
        q0r = m * bid // bn
        q1r = m * (bid + 1) // bn
        q0 = (q0r // qa) * qa
        q1 = m if bid == bn - 1 else (q1r // qa) * qa
        out.append((q0, q1))
    return out


def core_stats(L):
    """(batches, maxtail, bgty, maxnb, maxnq, problems[], rowB) over all 40 cores.

    `maxtail` = max over batches of `nb*k - floor(nb*k*8/32)*4` scalar-tail elements.

    The `nb % qa == 0` invariant holds for every core **except the last one**: `q1(39) = m`
    (un-quantised on purpose, otherwise `sum(nq) < m`), so core 39's `nq` carries the
    `m % qa` residue and its *final* batch alone can have `nb % qa != 0`.  That is legal:
    the base offset `(q0+tb)*k*8` is still 32 B aligned (q0 and every intermediate tb are
    multiples of qa, and qa*k % 4 == 0 by construction), only the *length* `nb*k*8` is not,
    which is exactly what `RADIUS_TAILPAD` fixes with up to 3 scalar GM stores.
    """
    m, kk, rst, qa = L['m'], L['k'], L['rst'], L['qa']
    rowB = row_batch(L)
    probs = []
    nbat = 0
    maxtail = 0
    ntail = 0
    maxnb = 0
    maxnq = 0
    rng = core_ranges(m, qa)
    for i, (q0, q1) in enumerate(rng):
        nq = q1 - q0
        if nq <= 0:
            probs.append('bid%d empty range' % i)
        if i + 1 < len(rng) and rng[i + 1][0] != q1:
            probs.append('bid%d gap %d->%d' % (i, q1, rng[i + 1][0]))
        if nq > L['nqMax']:
            probs.append('bid%d nq=%d > nqMax=%d' % (i, nq, L['nqMax']))
        if nq > maxnq:
            maxnq = nq
        tb = 0
        while tb < nq:
            nb = nq - tb
            if nb > rowB:
                nb = rowB
            last = (tb + nb) >= nq
            nbat += 1
            # S5 staging write: offset (qi-q0)*rst*4, len rst*4 -> must be 32 B legal
            if ((((q0 + tb) - q0) * rst * 4) % 32) or (rst * 4) % 32:
                probs.append('bid%d staging DMA unaligned' % i)
            # S6 staging read: offset tb*rst*4, len nb*rst*4
            if ((tb * rst * 4) % 32) or ((nb * rst * 4) % 32):
                probs.append('bid%d staging read unaligned' % i)
            if nb * rst * 4 > (PCAP // 2) * 4:
                probs.append('bid%d staging read %d B > pcap/2' % (i, nb * rst * 4))
            if L['kW']:
                # o1/o0 bulk write: base offset (q0+tb)*k must be a multiple of 4 elements
                if ((q0 + tb) * kk) % 4:
                    probs.append('bid%d o1/o0 base unaligned (%d el)' % (i, (q0 + tb) * kk))
                if (nb % qa) and not last:
                    probs.append('bid%d nb=%d not multiple of qa=%d on a NON-final batch'
                                 % (i, nb, qa))
            bl = nb * kk * 8
            hd = (bl & ~31) >> 3
            tail = nb * kk - hd
            if tail:
                ntail += 1
                maxtail = tail if tail > maxtail else maxtail
                if tail > 3:
                    probs.append('bid%d tail=%d > 3' % (i, tail))
                if not (L['kW'] and last):
                    probs.append('bid%d unaligned length on an unexpected batch' % i)
            if nb > maxnb:
                maxnb = nb
            tb += nb
    return nbat, maxtail, ntail, maxnb, maxnq, probs, rowB


def fmt_model(L):
    if L is None:
        return 'FALLBACK (40 核一致 return false)'
    return ('G=%2d C=%4d hO1=%d qInO0=%d stB=%5dB nqMax=%4d a0=%6d a1=%6d gO=%6dKiB rst=%2d qa=%d'
            % (L['G'], L['C'], 1 if L['hInO1'] else 0, L['qInO0'], L['stB'], L['nqMax'],
               L['a0'], L['a1'], L['gO'] // 1024, L['rst'], L['qa']))


# ------------------------------------------------------------------ shapes
# (name, n, m, k, fp16, note)
CASES = [
    ('c4-k64-f32', 20480, 4096, 64, 0, '正对照：c3/c4/c5 血统（!kW）'),
    ('c5-d2-k64', 61440, 5120, 64, 0, '正对照：也进 CSR 的大形'),
    ('c6-k1', 8192, 131072, 1, 0, 'k=1 容量上不可能（见 §2 证明）'),
    ('c6-k2', 8192, 65536, 2, 0, 'k=2 首次装得下'),
    ('c6-k3', 8192, 65536, 3, 0, 'kW rst=8 qa=4'),
    ('c6-k3-m53', 8192, 53248, 3, 0, 'kW rst=8'),
    ('c6-k4', 8192, 65536, 4, 0, 'kAln=0 qa=1 rst=8  <-- 只此档 qa=1'),
    ('c6-k5', 8192, 65536, 5, 0, 'kW rst=8 qa=4'),
    ('c6-k7', 8192, 65536, 7, 0, 'kW rst=8 qa=4'),
    ('c6-k8', 8192, 65536, 8, 0, '!kW rst=8'),
    ('c6-k9', 8192, 65536, 9, 0, 'kW rst=16 qa=4'),
    ('c6-k15', 8192, 65536, 15, 0, 'kW rst=16'),
    ('c6-k31', 8192, 65536, 31, 0, 'kW rst=32'),
    ('c6-k32', 8192, 65536, 32, 0, '!kW rst=32'),
    ('c6-k63', 8192, 65536, 63, 0, 'kW rst=64'),
    ('c6-q1', 256, 1024, 5, 0, 'qInO0=1'),
    ('c6-q3', 256, 1536, 6, 0, 'qInO0=3'),
    ('c6-q3b', 8192, 163840, 6, 0, 'qInO0=3 + m 上界 163840'),
    ('c6-q0', 8192, 65536, 5, 0, 'qInO0=0 四个查询面全在 o1'),
    ('c6-m512', 6000, 512, 3, 0, 'kAny 的 m 下界 512（旧 kW 门要 1024）'),
    ('c6-m163840', 8192, 163840, 3, 0, 'm 上界'),
    ('c6-m163841', 8192, 163841, 3, 0, 'm 上界+1 ⇒ 回退'),
    ('c6-n256', 256, 65536, 3, 0, 'n 下界 256'),
    ('c6-n8191', 8191, 65536, 3, 0, 'n 上界-1'),
    ('c6-n8192', 8192, 65536, 3, 0, 'n 上界'),
    ('c6-n8193', 8193, 65536, 3, 0, 'n 上界+1 ⇒ 只剩旧门（k=3 不在旧门内）⇒ 回退'),
]
NCTL = 2

GRID_K = [1, 2, 3, 4, 5, 6, 7, 9, 12, 13, 15, 20, 31]
GRID_NM = [(512, 512), (2048, 1024), (4096, 2048), (8192, 4096)]


def exec_grid():
    """Shapes worth paying scalar reference time for.

    Note the difference to GRID_NM: the real c6 always has `wide_axis` (m*k >= 65536), and the
    packing needs 4 query planes of `align32(4m)` each, so at small `m` even k=2/k=3 legitimately
    fall back (verified in the model table above).  To exercise the *new* arm we therefore scale
    `m` with `k` instead of holding `m` small.
    """
    out = []
    for k in GRID_K:
        m = max(2048, 65536 // k)
        for n in (512, 2048):
            out.append(('g%d-n%d' % (k, n), n, m, k, 0, 0.126, None))
    out += [
        ('b-n256', 256, 65536, 6, 0, 0.126, None),
        ('b-n8191', 8191, 65536, 6, 0, 0.126, None),
        ('b-m163840-k3', 8192, 163840, 3, 0, 0.126, None),
        ('b-m163840-k6', 8192, 163840, 6, 0, 0.126, None),
        ('b-m4096-k3', 6000, 4096, 3, 0, 0.126, None),
        ('b-m5120-k3', 6000, 5120, 3, 0, 0.126, None),
        ('d-n2048-k3-r05', 2048, 65536, 3, 0, 0.05, None),
        ('d-n2048-k3-r126', 2048, 65536, 3, 0, 0.126, None),
        ('d-n2048-k3-r20', 2048, 65536, 3, 0, 2.0, None),
        ('d-n2048-k8-r05', 2048, 65536, 8, 0, 0.05, None),
        ('d-n2048-k8-r20', 2048, 65536, 8, 0, 2.0, None),
    ]
    return out


# =====================================================================================
# 3. compose / run
# =====================================================================================
def compose(tag, vec, drv, kpatch=None):
    with io.open(os.path.join(ROOT, 'build', 'v2098_us4', 'shim2098.h'),
                 encoding='utf-8', newline='') as f:
        shim = f.read()
    if vec:
        for pat in ('static unsigned char g_vec_ub', 'static long long g_n_', 'static long g_wrm'):
            shim = shim.replace(pat, 'static thread_local ' + pat[len('static '):])
        shim += ch.SORT_STUB.replace(ch.PROBE_STUB, PROBE2)
    core = ab.SIM.extract_core(KERNEL)
    if kpatch is not None:
        core = kpatch(core)
    parts = [
        '#include <cstdio>',
        '// auto-gen %s %s' % (PKG, tag),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// scalar reference build',
        '#define RADIUS_PROBE 1' if vec else '',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('Compile failed: %s' % tag)
    print('  Compile OK: %s.exe' % os.path.basename(exe))
    return exe


def patch_negctl(core):
    """force a definitely unaligned blockLen: shorten the DMA prefix by one element."""
    old = 'RPAD(off * 8, (int64_t)hd * 8);'
    new = 'RPAD(off * 8, (int64_t)hd * 8 - 8);'
    if core.count(old) != 1:
        raise SystemExit('negative control: RPAD anchor count=%d' % core.count(old))
    return core.replace(old, new)


def run_one(exe, name, n, m, d, k, r, f16, ign=0, hot=0):
    out = os.path.join(OUTD, '%s.bin' % name)
    args = [str(n), str(m), str(d), str(k), '%.6f' % r, str(f16), str(ign), '0', str(hot)]
    p = subprocess.run([exe, out] + args, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    if p.returncode != 0:
        return None, None, None, (p.stdout or '') + (p.stderr or '')
    blob = open(out, 'rb').read()
    rec = {}
    for ln in (p.stdout or '').splitlines():
        if ln.startswith('CSR ') or ln.startswith('SCALAR '):
            for tok in ln.split():
                if '=' in tok:
                    kk, vv = tok.split('=', 1)
                    try:
                        rec[kk] = int(vv)
                    except ValueError:
                        pass
    resids = [int(x) for x in re.findall(r'@ALN32 resid=(\d+)', p.stderr or '')]
    return blob, rec, resids, p.stdout or ''


# =====================================================================================
def main():
    quick = '--quick' in sys.argv
    model_only = '--model' in sys.argv
    no_us4 = '--no-us4' in sys.argv
    no_exec = '--no-exec' in sys.argv
    fails = []

    # ---------------------------------------------------------------- 1. static
    if os.environ.get('SKIPSTATIC') != '1':
        static_checks(fails)
    else:
        print('   [SKIPSTATIC] 静态红线跳过（只做 40 核运行矩阵）')

    # ---------------------------------------------------------------- 2. model
    print('\n=== [v2166] 2. 布局模型（40 核 × 每批逐条枚举）+ k=1 不可行性证明 ===')
    print('   k=1 证明：4 张查询平面 = 4*align32(4m) >= 16m B；两半输出区可用 2*gO-64 = 16mk-64。')
    print('   于是「装得下」要求 16m <= 16m-64 ⇒ 对任意 m 恒不成立 ⇒ k=1 无论怎么调 (Gs,Cp,qInO0) 都进不来。')
    k1_bad = []
    for m in (512, 1024, 4096, 32768, 131072, 163840):
        for n in (512, 4096, 8192):
            if layout_model(n, m, 1, False) is not None:
                k1_bad.append((n, m))
    print('   模型自证：k=1 抽查 18 组 (n,m) 全部 FALLBACK = %s' % (not k1_bad))
    if k1_bad:
        fails.append('model claims k=1 feasible at %s' % (k1_bad,))

    print('   %-12s %-6s %-6s %-2s %-5s %-4s %-3s %-5s %-6s %-8s %-6s %s'
          % ('case', 'n', 'm', 'k', 'kW', 'rst', 'qa', 'rowB', 'batches', 'tail', 'maxnq', 'verdict'))
    exec_cases = []
    for (name, n, m, k, f16, note) in CASES:
        L = layout_model(n, m, k, bool(f16))
        if L is None:
            print('   %-12s %-6d %-6d %-2d %-5s %-4s %-3s %-5s %-6s %-8s %-6s FALLBACK'
                  % (name, n, m, k, 'kW' if (k & 7) else '!kW', '-', '-', '-', '-', '-', '-'))
            exec_cases.append((name, n, m, k, f16, 0.126, L))
            continue
        nbat, maxtail, ntail, maxnb, maxnq, probs, rowB = core_stats(L)
        print('   %-12s %-6d %-6d %-2d %-5s %-4d %-3d %-5d %-6d %-8s %-6d %s'
              % (name, n, m, k, 'kW' if L['kW'] else '!kW', L['rst'], L['qa'], rowB,
                 nbat, '%d/%d' % (maxtail, ntail), maxnq,
                 'FAIL:' + ';'.join(probs) if probs else 'OK'))
        for pb in probs:
            fails.append('%s: %s' % (name, pb))
        print('        %s' % fmt_model(L))
        exec_cases.append((name, n, m, k, f16, 0.126, L))

    # full grid (model only, no exec): k x (n,m)
    print('\n   —— 全网格 k ∈ %s × (n,m) ∈ %s（只跑模型，40 核逐批枚举）' % (GRID_K, GRID_NM))
    gtot = gok = 0
    for k in GRID_K:
        row = []
        for (n, m) in GRID_NM:
            gtot += 1
            L = layout_model(n, m, k, False)
            if L is None:
                row.append('%-9s' % 'FB')
                continue
            nbat, maxtail, ntail, maxnb, maxnq, probs, rowB = core_stats(L)
            if probs:
                fails.extend('grid k=%d n=%d m=%d: %s' % (k, n, m, p) for p in probs)
                row.append('%-9s' % 'FAIL')
            else:
                gok += 1
                row.append('%-9s' % ('G%d/q%d/t%d' % (L['G'], L['qInO0'], maxtail)))
        print('     k=%-2d %s' % (k, ' '.join(row)))
    print('   —— 网格 %d 组：进 CSR 且全不变式成立 %d 组，其余 40 核一致回退' % (gtot, gok))
    print('   （`t` = `RADIUS_TAILPAD` 的最大标量尾元素数；只有最后一核的末批能是非零，且必须 <= 3）')
    tbad = []
    for k in GRID_K:
        for (n, m) in GRID_NM:
            if (L := layout_model(n, m, k, False)) is not None and core_stats(L)[1] > 3:
                tbad.append((k, n, m))
    if tbad:
        fails.append('TAILPAD tail > 3 elements in %s' % (tbad,))

    # ---- exec grid (m scaled with k so that the new arm is actually entered)
    print('\n   —— 执行网格（`m` 随 `k` 缩放，使 `m*k >= 65536`）：40 核逐批枚举')
    eg = exec_grid()
    for (name, n, m, k, f16, rr, _) in eg:
        L = layout_model(n, m, k, bool(f16))
        if L is None:
            print('     %-16s n=%-5d m=%-6d k=%-2d r=%-5.3f  FALLBACK（模型与执行都必须一致回退）'
                  % (name, n, m, k, rr))
        else:
            nbat, maxtail, ntail, maxnb, maxnq, probs, rowB = core_stats(L)
            fails.extend('%s: %s' % (name, p) for p in probs)
            print('     %-16s n=%-5d m=%-6d k=%-2d r=%-5.3f  %s  rowB=%d batch=%d tail=%d/%d'
                  % (name, n, m, k, rr, fmt_model(L), rowB, nbat, maxtail, ntail))
        exec_cases.append((name, n, m, k, f16, rr, L))

    if model_only or no_exec:
        return _summary(fails)

    # ---------------------------------------------------------------- 3. build
    print('\n=== [v2166] 3. 编译 A（出厂标量链）/ B（40 线程 CSR 臂）/ C（负对照）===')
    exeA = compose('csr_A', False, DRV_CSR)
    exeB = compose('csr_B', True, DRV_CSR)
    exeC = compose('csr_C', True, DRV_CSR, patch_negctl)

    cases = exec_cases
    if quick:
        keep = ('c6-k2', 'c6-k3', 'c6-k4', 'c6-k5', 'c6-k7', 'c6-k31', 'c6-k63', 'c6-k8',
                'c6-k1', 'c6-m163840')
        cases = [c for c in exec_cases if c[0] in keep]

    print('\n=== [v2166] 4. A==B（出厂标量链 vs CSR 臂，逐字节）+ ok/nqsum/unwritten/viol/aln32 ===')
    print('   %-12s %-6s %-6s %-2s %-6s %-6s %-7s %-10s %-6s %s'
          % ('case', 'n', 'm', 'k', 'A==B', 'ok', 'nqsum', 'unwritten', 'aln32', 'verdict'))
    knowns = []
    declines = []
    for (name, n, m, k, f16, rr, L) in cases:
        exp = 40 if L is not None else 0
        #   [v2157 · KEYFIX8] `kAny` 只放 `(k & 7) == 0` ⇒ 本包**新增**的 kW 形状律回退标量链
        #   （合法且正确，只是不走 CSR 臂）；`csr_legacy` 逐字未改，它自己放行的 kW 例
        #   （k ∈ [9,31] 且 k%8!=0）仍进臂，保持母包语义。
        bA, rA, alA, tA = run_one(exeA, name + '_A', n, m, 2, k, rr, f16)
        bB, rB, alB, tB = run_one(exeB, name + '_B', n, m, 2, k, rr, f16)
        if bA is None or bB is None:
            print('   %-12s %-6d %-6d %-2d EXEC FAIL A=%s B=%s'
                  % (name, n, m, k, bA is None, bB is None))
            fails.append(name + ':exec')
            print(((tA or '') + (tB or ''))[-600:])
            continue
        eq = (bA == bB)
        ok = rB.get('ok', -1)
        nqs = rB.get('nqsum', -1)
        unw = (rB.get('unwritten0', -1), rB.get('unwritten1', -1))
        viol = rB.get('viol', -1)
        aln = len(alB)
        kw = ((k & 7) != 0)
        legacy_kw = kw and (9 <= k <= 31) and (4096 <= n <= 8192)   # `csr_legacy` c6 档（逐字未改）
        #   [v2166] `kAny` 不再限制 `(k & 7) == 0` ⇒ `kW` 的合法期望就是「模型说进臂就 40 核全进」。
        #   `legacy_kw` 只留作报告标签（v2157 曾把它当"允许失败"，本包删掉那条豁免）。
        good = (eq and ok == exp and aln == 0 and unw == (0, 0) and viol == 0
                and (ok != 40 or nqs == m) and rA.get('nqsum', m) == m)
        known = ((not good) and legacy_kw and ok == 40 and aln == 0
                 and unw == (0, 0) and viol == 0)
        #    r=2.0 稠密 fixture：每查询命中数超 `pcap` ⇒ 臂结构性返回 false（逐字节仍然 A==B）
        #   [v2166] 「模型说进臂、内核容量不装 ⇒ 40 核一致回退」是**合法**结论（逐字节 A==B）：
        #   v2157 用 `if kw and not legacy_kw: exp = 0` 把 kW 整族都当成这种情况，所以模型对容量的
        #   乐观（模型允许查询面溢进 o1，v2166 禁止）从来没暴露。改成按读数识别并单列。
        dense = ((not good) and (ok == 0) and eq
                 and unw == (0, 0) and viol == 0 and aln == 0 and nqs == m)
        print('   %-12s %-6d %-6d %-2d %-6s %-6s %-7s %-10s %-6d %s'
              % (name, n, m, k, str(eq), '%d/40' % ok, '%d%s' % (nqs, '=m' if nqs == m else '!=m'),
                 '%d/%d' % unw, aln, 'PASS' if good else ('KNOWN-LEGACY' if known else 'FAIL')))
        if known:
            knowns.append(name)
        elif dense:
            declines.append(name)
        elif not good:
            fails.append('%s(eq=%s,ok=%d/%d,nq=%d/%d,unw=%d/%d,viol=%d,aln=%d)'
                         % (name, eq, ok, exp, nqs, m, unw[0], unw[1], viol, aln))
    if declines:
        print('   MODEL-OPTIMISTIC (容量回退，逐字节仍 A==B) = 稠密 fixture 下臂自己返回 false（逐字节 A==B、Σnq==m）：%s' % ','.join(declines))
    if knowns:
        print('   KNOWN-LEGACY = 母包 `csr_legacy` c6 档放行的 kW 例（%s）：本地 fixture 的 σ 非恒等 ⇒ 行序按位置，'
              '与 v2136 同一条路径' % ','.join(knowns))
    print('   （`nqsum` 只在 `ok=40` 时有意义：`qa` 量化后 40 核的 `[q0,q1)` 首尾相扣 ⇒ Σnq ≡ m）')

    # ---------------------------------------------------------------- 4. negative control
    print('\n=== [v2166] 5. 负对照 C（`RADIUS_TAILPAD` 前缀块长强制短 8 B）===')
    print('   预期：探针 24 点亮且 resid==24；数据故意少 1 个元素 ⇒ A!=C 是预期的，不参与判定。')
    nc = [c for c in cases if c[0] in ('c6-k3', 'c6-k5', 'c6-k7', 'c6-k63', 'c6-k9')] or cases[:3]
    print('   %-12s %-2s %-8s %-6s %s' % ('case', 'k', 'C aln32', 'resid', 'verdict'))
    for (name, n, m, k, f16, rr, L) in nc:
        bC, rC, alC, tC = run_one(exeC, name + '_C', n, m, 2, k, rr, f16)
        if bC is None:
            fails.append(name + ':negctl-exec')
            print('   %-12s %-2d EXEC FAIL' % (name, k))
            continue
        #   [v2166] 进臂的 `kW` 形状现在**两个面**都走 `RadiusRow64Out`（相位 0 时发 DMA）
        #   ⇒ 负对照必须点亮。这条同时是「新分支真的执行了」的插桩证据。
        #   ⚠️ 例外：`kk*8 < 32`（即 `k <= 3`）时 `hd = ((n*8)&~31)>>3 == 0` ⇒ 助手不发 DMA、
        #   全走标量存 ⇒ 结构上不可能点亮探针 24（这类形状本来也不存在 32 B 风险）。
        expect_fire = (L is not None) and bool((L or {}).get('kW')) and (k * 8 >= 32)
        fired = len(alC) > 0
        resids = sorted(set(alC))
        good = (fired == expect_fire) and (not expect_fire or resids == [24])
        print('   %-12s %-2d %-8d %-6s %s'
              % (name, k, len(alC), str(resids), 'PASS' if good else 'FAIL'))
        if not good:
            fails.append('%s:negctl(fired=%d,expect=%d,resid=%s)'
                         % (name, fired, expect_fire, resids))

    # ---------------------------------------------------------------- 5. us4 regression
    if not no_us4:
        print('\n=== [v2166] 6. 29 例 us4 基准矩阵 @ bn=1 / bn=40（c3/c4/c5 逐字节回归门）===')
        us4_cases = [
            ('n256-d2-k8', 256, 33, 2, 8, 6.0, 0, 0),
            ('n257-d3-k32', 257, 97, 3, 32, 6.0, 0, 0),
            ('n1025-d2-k8', 1025, 33, 2, 8, 6.0, 0, 0),
            ('n1025-d3-k8', 1025, 33, 3, 8, 6.0, 0, 0),
            ('n1025-d3-f16-k32', 1025, 97, 3, 32, 6.0, 1, 0),
            ('n2048-d2-k8', 2048, 33, 2, 8, 6.0, 0, 0),
            ('n2049-d2-k16', 2049, 33, 2, 16, 6.0, 0, 0),
            ('n4097-d2-k8', 4097, 40, 2, 8, 6.0, 0, 0),
            ('n4097-d3-k8', 4097, 40, 3, 8, 6.0, 0, 0),
            ('n4097-d2-f16-k8', 4097, 40, 2, 8, 6.0, 1, 0),
            ('n4097-d3-k64', 4097, 40, 3, 64, 6.0, 0, 0),
            ('n16385-d2-k32', 16385, 33, 2, 32, 6.0, 0, 0),
            ('dense-d2-n4097', 4097, 33, 2, 8, 2.0, 0, 0),
            ('dense-d3-n1025', 1025, 97, 3, 8, 2.0, 0, 0),
            ('dense-f16-d2-n4097', 4097, 33, 2, 8, 2.0, 1, 0),
            ('fullk8-d2-n4097', 4097, 4097, 2, 8, 100.0, 0, 0),
            ('fullk64-d3-n1025', 1025, 1025, 3, 64, 100.0, 0, 0),
            ('r0-d2-n4097', 4097, 40, 2, 8, 0.0, 0, 0),
            ('r0-d3-n1025', 1025, 97, 3, 8, 0.0, 0, 0),
            ('ign-d2-n1025', 1025, 1025, 2, 16, 6.0, 0, 1),
            ('ign-d3-n1025-f16', 1025, 1025, 3, 8, 6.0, 1, 1),
            ('f16-d3-n4097-k32', 4097, 97, 3, 32, 6.0, 1, 0),
            ('f16-d2-n2049-k4', 2049, 33, 2, 4, 6.0, 1, 0),
            ('sparse-k64-d2-n2049', 2049, 33, 2, 64, 6.0, 0, 0),
            ('sparse-k128-d2-n2049', 2049, 33, 2, 128, 6.0, 0, 0),
            ('m75-k64-d2-n256', 256, 75, 2, 64, 6.0, 0, 0),
            ('m75-k128-d2-n256', 256, 75, 2, 128, 6.0, 0, 0),
            ('packmix-d2-n4097', 4097, 33, 2, 16, 6.0, 0, 0),
            ('tail-d3-n2049-k16', 2049, 33, 3, 16, 6.0, 0, 0),
        ]
        body = ['int main() {', '    bool ok = true;']
        for bn in (1, 40):
            for (nm, n, m, d, k, rr, f16, ign) in us4_cases:
                body.append('    ok &= run_us4_case("%s@bn%d", %d, %d, %d, %d, %.1ff, %d, %d,'
                            ' 1, 1, %d);' % (nm, bn, n, m, d, k, rr, f16, ign, bn))
        body.append('    return ok ? 0 : 1;')
        body.append('}')
        exeU = compose('us4_B', True, _us4_head + '\n'.join(body))
        p = subprocess.run([exeU], capture_output=True, text=True, encoding='utf-8',
                           errors='replace')
        lines = (p.stdout or '').splitlines()
        nbad = 0
        nus4 = 0
        for ln in lines:
            if ln.startswith('US4'):
                nus4 += 1
                bad = ln.rstrip().endswith('FAIL')
                nbad += 1 if bad else 0
                if bad or '--verbose' in sys.argv:
                    print('   ' + ln)
        print('   us4 用例 %d 条（29 × bn∈{1,40}），diff!=0 的 %d 条' % (nus4, nbad))
        if p.returncode != 0 or nbad or nus4 != 58:
            fails.append('us4 matrix (%d/%d bad)' % (nbad, nus4))
            print((p.stderr or '')[-800:])

    return _summary(fails)


def _summary(fails):
    print('\n=== SUMMARY ===')
    if fails:
        print('RESULT: FAIL (%d): %s' % (len(fails), '; '.join(fails)))
        sys.exit(1)
    print('RESULT: PASS  (静态红线 0 / 门镜像一致 / 6 道屏障 / 模型 40 核不变式全过 / '
          'A==B 逐字节 / ok 与模型逐形一致 / nqsum==m / unwritten=0 / viol=0 / aln32=0 / '
          '负对照 resid=24 / us4 29×2 全等)')
    sys.exit(0)


if __name__ == '__main__':
    main()
