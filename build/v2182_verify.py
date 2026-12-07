# -*- coding: utf-8 -*-
"""`ops/radius/v2182-c6-s3-bisect` 门禁：静态红线 + 唯一变量审计 + `shHist` 分支闸语义网格。

唯一变量（`op_kernel/radius.cpp`，相对父包 `v2179-c6-bisect-s3` = T59 那发）：
  在 L4408 `const bool shHist = ...;` 之后、`if (shHist) {` 之前插入**一条**语句
      `if (kW && !shHist) { return true; }`
  ⇒ `kW` 且 `shHist==false` 的核在阶段 3 入口 return；其余一切逐字节不动。

判据（预登记，见包内 NOTES.md §4）：
  A. 静态：4 文件合计 < 390000 B、CRLF=0、控制字符=0、`currentWorkspace[0] = 0;`、
     禁用 API 0、`(float)(<unsigned>)` 0；
  B. 唯一变量：与父包内核的差异 = **1 个 insert hunk**（13 行：12 行注释 + 1 行语句），
     位置严格落在 `const bool shHist` 与 `if (shHist) {` 之间；
     `PipeBarrier<PIPE_ALL>()` / `syncAll(` / `RadiusCsrPrefixVec<DD>(` / `{(uint16_t)40u` /
     `DataCopyPad(` 计数全部 ±0；T59 闸 `if (kW) { return true; }` 仍在（**必须仍在**，
     否则 RE 读数不再等于"阶段 3 内有炸点"）；
  C. 语义（hostsim，`bn=40` 判题拓扑）：
     - 全形：B（本包）与 P（父包内核，同 harness 编译）**逐字节相同** ⇒ 闸不改任何落到输出上的语义；
     - `!kW` 形：B 与 A（出厂标量链 golden）逐字节相同、`unwritten=(0,0)`；
     - `kW` 形：`ok==40`、`unwritten==(n,m)`（阶段 3 和 T59 闸都在阶段 4 之前，一条输出也不写）；
     - 机制：插桩体 I（只在闸的 `return true;` 前加 `RadiusProbeHook(13, 0)`）的 `ngate`
       必须 == `40 if (kW and not shHist) else 0` ⇒ 闸**只在** `kW ∧ !shHist` 上触发；
     - 几何：探针 14/15（`gs`/`cp`，40 核累加）÷40 == 静态预测的 `(G, C)`；
       并覆盖 `shHist==true`（C∈{1024,576,256}）与 `shHist==false`（C∈{144}）两支。

用法：
  python -X utf8 -B build/v2182_verify.py            # 全跑
  python -X utf8 -B build/v2182_verify.py --static   # 只跑 A/B
  python -X utf8 -B build/v2182_verify.py --quick    # 只跑核心 5 形
"""
import difflib
import hashlib
import importlib.util
import io
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
PKG = 'v2182-c6-s3-bisect'
PARENT = 'v2179-c6-bisect-s3'
PKGDIR = os.path.join(ROOT, 'ops', 'radius', PKG)
PARDIR = os.path.join(ROOT, 'ops', 'radius', PARENT)
REL = [('op_kernel', 'radius.cpp'), ('op_kernel', 'radius_tiling.h'),
       ('op_kernel', 'tiling_key_radius.h'), ('op_host', 'radius.cpp')]
PATHS = [os.path.join(PKGDIR, s, n) for (s, n) in REL]
KERNEL, TILH, TKEY, HOST = PATHS[0], PATHS[1], PATHS[2], PATHS[3]
OUTD = os.path.join(ROOT, 'build', 'v2182_verify_out')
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
GATE = 'if (kW && !shHist) { return true; }'
T59 = 'if (kW) { return true; }'
ANCHOR = 'const bool shHist = (!useHalo) && (C >= 256) && ((C & 7) == 0);'


# ===================================================================================== A
def static_checks(fails):
    print('=== [v2182] 1. 静态红线（4 文件 / CRLF / workspace / 禁用 API）===')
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
                 ANCHOR):
        if must not in KSRC:
            fails.append('anchor missing: %s' % must[:60])
    ng = KSRC.count(GATE)
    nt59 = KSRC.count(T59)
    print('   —— 本闸 `%s` 计数 %d（须 1）；T59 闸 `%s` 计数 %d（须 1）' % (GATE, ng, T59, nt59))
    if ng != 1:
        fails.append('gate count %d != 1' % ng)
    if nt59 != 1:
        fails.append('T59 gate count %d != 1（RE 读数就不再等于"阶段 3 内有炸点"）' % nt59)
    return tot


# ===================================================================================== B
def diff_audit(fails):
    print('\n=== [v2182] 2. 唯一变量审计（v2182 vs v2179 内核逐行）===')
    a = PSRC.split('\n')
    b = KSRC.split('\n')
    ops = [x for x in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes()
           if x[0] != 'equal']
    print('   差异块 %d 个（期望 1 个 insert）' % len(ops))
    for tag, i1, i2, j1, j2 in ops:
        print('     %s v2179 L%d-%d → v2182 L%d-%d（父 %d 行 → 子 %d 行）'
              % (tag, i1 + 1, i2, j1 + 1, j2, i2 - i1, j2 - j1))
        for ln in b[j1:j2]:
            print('       + ' + ln)
    if len(ops) != 1:
        fails.append('diff hunks %d != 1' % len(ops))
    if ops and ops[0][0] != 'insert':
        fails.append('diff not insert: %s' % [x[0] for x in ops])
    if len(ops) == 1:
        tag, i1, i2, j1, j2 = ops[0]
        new = b[j1:j2]
        if GATE not in '\n'.join(new):
            fails.append('hunk lacks the gate statement')
        if len(new) != 13:
            fails.append('hunk lines %d != 13（12 注释 + 1 语句）' % len(new))
        # 位置：父包 `shHist` 定义之后、`if (shHist) {` 之前
        i_sh = next(i for i, ln in enumerate(a) if ANCHOR in ln)
        i_if = next(i for i, ln in enumerate(a) if ln.strip() == 'if (shHist) {')
        good = (i1 == i_sh + 1 and i2 == i1 and i_if == i1)
        print('   插入点：父 L%d（`shHist` 定义）之后、父 L%d（`if (shHist) {`）之前 ⇒ 插在父 L%d 后：%s'
              % (i_sh + 1, i_if + 1, i1, 'OK' if good else 'BAD'))
        if not good:
            fails.append('insert not between shHist def and if (shHist)')
    for pat, want in ((r'PipeBarrier<PIPE_ALL>\(\)', 0), (r'syncAll\(', 0),
                      (r'RadiusCsrPrefixVec<DD>\(', 0), (r'\{\(uint16_t\)40u', 0),
                      (r'DataCopyPad\(', 0), (r'if \(kW\) \{ return true; \}', 0)):
        d = len(re.findall(pat, KSRC)) - len(re.findall(pat, PSRC))
        print('   相对父包 `%s` %+d（期望 %+d）' % (pat, d, want))
        if d != want:
            fails.append('count changed: %s %+d != %+d' % (pat, d, want))


# ===================================================================================== C
def layout_v2173(n, m, k, dd=2, fp16=False):
    """逐行移植 `v2179` L4090-L4158 的布局搜索（`!haloG`、`qsMin=nqA`）。

    返回 (G, C, hInO1, qInO0, gO, shHist) 或 None（`return false`）。
    `shHist` = `(!useHalo) && (C >= 256) && ((C & 7) == 0)`（本仓 `haloG` 恒 false ⇒ `useHalo` 恒 false）。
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
        if a0 + 32 > gO:
            return None
        return (G, C, False, nqA, gO, C >= 256 and (C & 7) == 0)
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
                return (gsC[ci], cp, hO1c, nqA, gO, cp >= 256 and (cp & 7) == 0)
    return None


def instrument_gate(core):
    """纯插桩：只在闸的 `return true;` 前加一次 `RadiusProbeHook(13, 0)`。

    不碰任何语义（B 与插桩体必须逐字节相同），只把"闸触发次数"记进探针 `g_pb[13]`；
    驱动按 40 线程汇总成 `ngate`。判据：`kW ∧ !shHist` ⇒ 40；其余 ⇒ 0。

    探针 id 13 另有常规站点 `RadiusProbeHook(13, nb);`（阶段 5 的 `nb` 上界），`!kW` 形会污染计数
    ⇒ 只在这个**测试用**插桩体里把它删掉（探针语句无语义，删掉不改输出；`B` 保持原样）。
    """
    out = core
    old = GATE
    new = 'if (kW && !shHist) { RadiusProbeHook(13, 0); return true; }'
    if out.count(old) != 1:
        raise SystemExit('instrument anchor count=%d' % out.count(old))
    out = out.replace(old, new)
    noise = 'RadiusProbeHook(13, nb);'
    if out.count(noise) != 1:
        raise SystemExit('probe-13 stage-5 anchor count=%d' % out.count(noise))
    out = out.replace(noise, '/* [v2182/I] id 13 让给闸计数 */;')
    return out


# 驱动打印里加一个 `ngate=`（= 40 线程的 `g_pb[13]` 之和）。只改文本，不改冻结文件。
_CSR0 = '''    std::printf("CSR ok=%d nqsum=%lld unwritten0=%lld unwritten1=%lld"'''
_CSR1 = '''    long long n13 = 0;
    for (int t = 0; t < 40; ++t) { n13 += pbv[t * 16 + 13]; }
    std::printf("CSR ok=%d ngate=%lld nqsum=%lld unwritten0=%lld unwritten1=%lld"'''
_ARGS0 = '                nok, (long long)nqsum'
_ARGS1 = '                nok, n13, (long long)nqsum'
if ch.DRV.count(_CSR0) != 1 or ch.DRV.count(_ARGS0) != 1:
    raise SystemExit('DRV anchors for ngate missing (csr=%d args=%d)'
                     % (ch.DRV.count(_CSR0), ch.DRV.count(_ARGS0)))
DRV = ch.DRV.replace(_CSR0, _CSR1).replace(_ARGS0, _ARGS1)


def compose_parent(tag, vec, drv, kpatch=None):
    saved = v6.KERNEL
    v6.KERNEL = os.path.join(PARDIR, 'op_kernel', 'radius.cpp')
    try:
        return v6.compose(tag, vec, drv, kpatch=kpatch)
    finally:
        v6.KERNEL = saved


# (name, n, m, k, fp16)  —— `C`/`shHist` 由模型预测，跑完逐形打印
KW_CASES = [
    ('kw9-n8192-m52028',  8192, 52028,  9, 0),   # 大 m ⇒ C=1024
    ('kw9-n8192-m5202',   8192,  5202,  9, 0),   # m%4!=0 ⇒ o1A=false ⇒ hN=1 ⇒ C=576
    ('kw9-n8192-m4002',   8192,  4002,  9, 0),   # C=256（shHist 边界，仍 true）
    ('kw9-n8192-m3002',   8192,  3002,  9, 0),   # C=144 ⇒ **shHist=false**（闸必须触发）
    ('kw9-n4096-m3002',   4096,  3002,  9, 0),   # 小 n：`plA` 减半 ⇒ 另一档几何
    ('kw11-n8192-m2200',  8192,  2200, 11, 0),   # qa=4 / 奇数 k
]
OKW_CASES = [
    ('k32-n8192-m2048',   8192,  2048, 32, 0),   # !kW ⇒ 闸恒惰性
    ('k64-n4096-m2048',   4096,  2048, 64, 0),   # c4/c5 同档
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
    print('\n=== [v2182] 3. 编译 A（出厂标量链）/ B（本包）/ P（父包 v2179）/ I（纯插桩体）===')
    exeA = v6.compose('v2182_A', False, DRV)
    exeB = v6.compose('v2182_B', True, DRV)
    exeP = compose_parent('v2182_P', True, DRV)
    exeI = v6.compose('v2182_I', True, DRV, kpatch=instrument_gate)
    exes = (exeA, exeB, exeP, exeI)

    cases = KW_CASES + OKW_CASES
    if quick:
        keep = {'kw9-n8192-m52028', 'kw9-n8192-m3002', 'kw9-n4096-m3002',
                'k32-n8192-m2048'}
        cases = [c for c in cases if c[0] in keep]

    print('\n=== [v2182] 4. `bn=40` 语义网格（B==P 全形；`!kW`: A==B 且 unwritten=(0,0)；'
          '`ngate`==40 iff kW∧!shHist）===')
    print('   %-20s %-5s %-6s %-3s %-4s %-5s %-4s %-4s %-5s %-5s %-6s %-4s %-13s %s'
          % ('case', 'n', 'm', 'k', 'kW', 'G', 'C', 'hO1', 'shH', 'B==P', 'A==B', 'ok',
             'unwritten', 'ngate,w=min|max'))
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
            print('   %-20s EXEC FAIL %s' % (name, probs))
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
        ng = r['I'].get('ngate', -1)
        if ok != 40:
            probs.append('ok=%d' % ok)
        if nqs != m:
            probs.append('nqsum=%d != m=%d' % (nqs, m))
        if viol != 0:
            probs.append('viol=%d' % viol)
        if L is None:
            if ok != -1 and ok != 0:
                probs.append('layout predicts FALLBACK but ok=%d' % ok)
            Gn = Cn = hO1 = shH = -1
        else:
            Gn, Cn, hO1, qs, gO, shH = L
            if L and Gn != -1 and (Gobs, Cobs) != (Gn, Cn):
                probs.append('probe (G,C)=(%d,%d) != model (%d,%d)' % (Gobs, Cobs, Gn, Cn))
        if kw:
            # 阶段 3 与父包 T59 闸都在阶段 4 之前 ⇒ 输出一条不写；全核唯一的 GM 写是阶段 2 的
            # 直方图暂存（`workspace=0` ⇒ 它落在 out 缓冲头部）：`hB = 1280 + 320*C` 字节
            # = `hB/8 = 40*(C+4)` 个 int64 槽 ⇒ 恰好**一半**全未写、另一半少掉这么多槽。
            mK = m * k
            hBw = ((1280 + 320 * Cn) // 8) if L else -1
            wr = [(mK - u) for u in unw]
            n_kw += 1
            if sorted(unw)[1] != mK:
                probs.append('kW: 缺"全未写"的那一半（unwritten=%s, m*k=%d）' % (unw, mK))
            if hBw > 0 and max(wr) != hBw:
                probs.append('kW: 直方图暂存 %d 槽 != hB/8=%d（C=%d 的第二通道核验）'
                             % (max(wr), hBw, Cn))
            if min(wr) != 0:
                probs.append('kW: 两半都被写（min written=%d，应有一半原封不动）' % min(wr))
        else:
            if unw != (0, 0):
                probs.append('unwritten=%s != (0,0)' % (unw,))
            n_okw += 1
        want_ng = 40 if (kw and shH == 0) else 0
        if ng != want_ng:
            probs.append('ngate=%d != %d（闸触发计数）' % (ng, want_ng))
        eqBP = blobs['B'] == blobs['P']
        eqAB = blobs['A'] == blobs['B']
        if not eqBP:
            probs.append('B != P（闸改了落到输出上的语义）')
        if not kw and not eqAB:
            probs.append('A != B（!kW 上不是 golden）')
        if kw:
            seen.setdefault((Cobs, int(bool(shH)) if shH >= 0 else -1, int(kw)), []).append(name)
        else:
            seen.setdefault((Cobs, -1, 0), []).append(name)
        fails.extend('%s: %s' % (name, p) for p in probs)
        print('   %-20s %-5d %-6d %-3d %-4s %-5d %-4d %-4d %-5s %-5s %-6s %-4d %-13s %d,w=%d|%d / %s'
              % (name, n, m, k, 'kW' if kw else '!kW', Gobs, Cobs,
                 hO1 if L else -1, shH if L else -1, eqBP, eqAB, ok,
                 '%d,%d' % unw, ng, min((m * k - u) for u in unw),
                 max((m * k - u) for u in unw),
                 'OK' if not probs else 'FAIL:' + ';'.join(probs)))
        sys.stdout.flush()

    print('\n   —— `kW` 形 %d 个 / `!kW` 形 %d 个' % (n_kw, n_okw))
    print('   —— 几何覆盖（C, shHist, kW）：')
    for key in sorted(seen, key=lambda x: (-x[0], x[1])):
        print('        C=%-4d shHist=%-2d kW=%d  ← %s'
              % (key[0], key[1], key[2], ', '.join(seen[key])))
    if not quick:
        have_t = any(1 in k[1:2] for k in seen if k[2] == 1)
        have_f = any(0 in k[1:2] for k in seen if k[2] == 1)
        print('   —— `kW` 两支覆盖：shHist=true %s / shHist=false %s'
              % ('YES' if have_t else 'NO', 'YES' if have_f else 'NO'))
        if not have_t:
            fails.append('geometry coverage missing: kW ∧ shHist=true')
        if not have_f:
            fails.append('geometry coverage missing: kW ∧ shHist=false（闸一次都没触发）')
    if n_kw < 3:
        fails.append('too few kW shapes exercised (%d)' % n_kw)
    if n_okw < 1:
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
          '唯一变量 = 1 个 insert hunk（阶段 3 入口 `kW ∧ !shHist` 闸）；'
          'T59 闸保留；`ngate` 只在 kW∧!shHist 上 = 40。' % tot)
    return 0


if __name__ == '__main__':
    sys.exit(main())
