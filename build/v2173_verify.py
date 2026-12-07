# -*- coding: utf-8 -*-
"""`ops/radius/v2173-c6-bisect` 门禁：静态红线 + 「只动一个函数体」审计 + bn=40 语义网格。

判据（预登记，见包内 NOTES.md §3）：
  A. 4 个上传文件合计 < 390000 B、CRLF = 0、控制字符 = 0；
  B. `currentWorkspace[0] = 0;` 保留、禁用 API 命中 0、`(float)(<无符号>)` 强转 0；
  C. v2173 与 v2172 的内核差异**只允许**落在 `RadiusRow64Out` 注释 + 函数体；
     `RadiusRow64Out` 调用点仍为 5 个，`pCN[(uint32_t)qi]` 仍为 5 处，`noinline` 仍为 5；
  D. `bn = 40` 语义网格（`k` 16 档 x `n` 5 档 = 80 shape）：
     A（出厂标量链）与 B（40 线程 CSR 臂）**逐字节相同**；
     `ok ∈ {0,40}`、`ok==40 ⇒ Σnq == m`、`unwritten == (0,0)`、`viol == 0`；
     探针 24（`@ALN32`，`DataCopyPad blockLen % 32 != 0`）**必须 0 次**（DMA 已删干净）；
     模型说结构性回退（`layout_model is None`）时 `ok` 必须为 0；
     `kW` 档真进臂（`ok == 40`）的 shape 数 >= 40（否则这条网格没验到 `kW`）。

用法：
  python -X utf8 -B build/v2173_verify.py            # 全跑
  python -X utf8 -B build/v2173_verify.py --quick    # 8 个代表 shape（k x n 各取边界）
  python -X utf8 -B build/v2173_verify.py --static   # 只跑 A/B/C（不编译、不执行）
"""
import difflib
import hashlib
import importlib.util
import io
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
PKG = 'v2173-c6-bisect'
PARENT = 'v2172-c6-csr-kw-fix'
PKGDIR = os.path.join(ROOT, 'ops', 'radius', PKG)
PARDIR = os.path.join(ROOT, 'ops', 'radius', PARENT)
REL = [('op_kernel', 'radius.cpp'), ('op_kernel', 'radius_tiling.h'),
       ('op_kernel', 'tiling_key_radius.h'), ('op_host', 'radius.cpp')]
PATHS = [os.path.join(PKGDIR, s, n) for (s, n) in REL]
KERNEL, TILH, TKEY, HOST = PATHS[0], PATHS[1], PATHS[2], PATHS[3]
OUTD = os.path.join(ROOT, 'build', 'v2173_verify_out')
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


def _read(p):
    with io.open(p, encoding='utf-8', newline='') as f:
        return f.read()


KSRC = _read(KERNEL)
HSRC = _read(HOST)
PSRC = _read(os.path.join(PARDIR, 'op_kernel', 'radius.cpp'))

# 与 frozen 门禁同一张禁用 API 表（`FORBIDDEN[:-1]` 是不带 `???` 标签的那 5 条）
FORBIDDEN = v6.FORBIDDEN[:-1]
BANNED = [(r'\bPRINTF\s*\(', 'PRINTF('), (r'\bgetenv\s*\(', 'getenv(')]

KS = [3, 5, 7, 8, 12, 15, 16, 24, 31, 32, 33, 40, 48, 55, 63, 64]
NS = [512, 1024, 2048, 4096, 6000]
R = 0.126


# ===================================================================================== A/B/C
def static_checks(fails):
    print('=== [v2173] 1. 静态红线（4 文件 / CRLF / workspace / 禁用 API）===')
    tot = 0
    for p in PATHS:
        raw = open(p, 'rb').read()
        tot += len(raw)
        crlf = raw.count(b'\r\n')
        txt = raw.decode('utf-8')
        ctrl = [c for c in txt if ord(c) < 0x20 and c not in '\n\t']
        print('   %-30s %7d B  CRLF=%d  ctrl=%d  md5=%s'
              % (os.path.relpath(p, PKGDIR).replace('\\', '/'), len(raw), crlf, len(ctrl),
                 hashlib.md5(raw).hexdigest()[:12]))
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

    ni = len(re.findall(r'\bnoinline\b', KSRC))
    ncall = len(re.findall(r'RadiusRow64Out\(gO[01], a\.o[01], ', KSRC))
    ncn = len(re.findall(r'pCN\[\(uint32_t\)qi\]', KSRC))
    print('   —— `noinline`=%d（须 5）/ `RadiusRow64Out` 调用点=%d（须 5）/ `pCN[qi]`=%d（须 5）'
          % (ni, ncall, ncn))
    if ni != 5:
        fails.append('noinline count %d != 5' % ni)
    if ncall != 5:
        fails.append('RadiusRow64Out call sites %d != 5' % ncall)
    if ncn != 5:
        fails.append('pCN id-indexed sites %d != 5' % ncn)
    for must in ('const int32_t qsMin = (int32_t)nqA;',
                 'const bool o1A = (((uint64_t)a.o1 & 31ull) == 0ull);',
                 'const int32_t hN = (f16s || !o1A) ? 1 : 2;',
                 'const uint64_t stB = 0ull;',
                 'if (a.m < (((kAny || !kW)) ? (int64_t)512 : (int64_t)1024)) { return false; }',
                 'if (kAny && (a.m > 163840)) { return false; }'):
        if must not in KSRC:
            fails.append('anchor missing: %s' % must[:60])
    return tot


def diff_audit(fails):
    """v2173 与 v2172 的内核差异必须**只**落在 `RadiusRow64Out`（注释 + 函数体）。"""
    print('\n=== [v2173] 2. 唯一变量审计（v2173 vs v2172 内核逐行）===')
    a = PSRC.split('\n')
    b = KSRC.split('\n')
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    bad = []
    hunks = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == 'equal':
            continue
        hunks.append((tag, i1 + 1, i2, j1 + 1, j2))
        # 允许区间：v2172 L3937-L3975（注释 + 函数体）/ v2173 同段（多 4 行注释）
        if not (3936 <= i1 + 1 <= 3976 and 3936 <= j1 + 1 <= 3981):
            bad.append((tag, i1 + 1, i2, j1 + 1, j2))
    print('   差异块 %d 个：%s' % (len(hunks), ' '.join('%s@v2172L%d-%d/v2173L%d-%d' % h for h in hunks)))
    if bad:
        fails.append('diff outside RadiusRow64Out: %s' % (bad,))
    for gone in ('RPAD(off * 8, (int64_t)hd * 8);',
                 'DataCopyPad(gt[(uint32_t)off], src, {1u, (uint32_t)(hd * 8), 0u, 0u, 0u});'):
        if gone in KSRC:
            fails.append('v2172 DMA line still present: %s' % gone[:40])
    if 'const int32_t ph = (int32_t)((((uint64_t)gp' in KSRC:
        fails.append('phase computation still present (DMA not fully removed)')
    n_pad = (KSRC.count('DataCopyPad(') - PSRC.count('DataCopyPad('))
    n_rpad = (len(re.findall(r'RPAD\(', KSRC)) - len(re.findall(r'RPAD\(', PSRC)))
    n_all = (len(re.findall(r'PipeBarrier<PIPE_ALL>\(\)', KSRC))
             - len(re.findall(r'PipeBarrier<PIPE_ALL>\(\)', PSRC)))
    print('   相对父包：`DataCopyPad(` %+d / `RPAD(` %+d / `PipeBarrier<PIPE_ALL>()` %+d'
          '（期望 -1 / -1 / -1）' % (n_pad, n_rpad, n_all))
    if (n_pad, n_rpad, n_all) != (-1, -1, -1):
        fails.append('delta not exactly one DMA prefix (pad=%d rpad=%d all=%d)' % (n_pad, n_rpad, n_all))
    i = KSRC.index('__aicore__ inline void RadiusRow64Out')
    j = KSRC.index('\n}', i)
    body = KSRC[i:j]
    code = '\n'.join(ln for ln in body.split('\n') if not ln.strip().startswith('//'))
    if 'DataCopyPad' in code or 'RPAD' in code:
        fails.append('helper body still has DMA (code)')
    if 'for (int32_t e = 0; e < n; ++e) {' not in code:
        fails.append('helper body is not the scalar-only loop')
    print('   helper 体（v2173 L%d–L%d，注释外的代码）纯标量：%s'
          % (KSRC.count('\n', 0, i) + 1, KSRC.count('\n', 0, j) + 1,
             'OK' if ('for (int32_t e = 0; e < n; ++e) {' in code and 'DataCopyPad' not in code)
             else 'FAIL'))


# ===================================================================================== D
def semantic_grid(fails, quick=False):
    print('\n=== [v2173] 3. 编译 A（出厂标量链）/ B（40 线程 CSR 臂）===')
    exeA = v6.compose('v2173_A', False, v6.DRV_CSR)
    exeB = v6.compose('v2173_B', True, v6.DRV_CSR)

    shapes = []
    for k in KS:
        m = max(2048, 65536 // k)
        for n in NS:
            shapes.append(('k%d-n%d' % (k, n), n, m, k))
    if quick:
        keep = {'k3-n512', 'k3-n6000', 'k7-n2048', 'k8-n1024', 'k15-n4096',
                'k32-n512', 'k40-n2048', 'k63-n6000', 'k64-n2048', 'k33-n6000'}
        shapes = [s for s in shapes if s[0] in keep]

    print('\n=== [v2173] 4. `bn=40` 语义网格：A==B 逐字节 + ok/Σnq/unwritten/viol/@ALN32 ===')
    print('   %-10s %-5s %-6s %-2s %-6s %-5s %-9s %-8s %-6s %-5s %s'
          % ('shape', 'n', 'm', 'k', 'A==B', 'ok', 'nqsum', 'unwritten', 'viol', 'aln32', 'verdict'))
    n_exec = 0
    n_kw_ok = 0
    n_okw_ok = 0
    n_decline = 0
    for (name, n, m, k) in shapes:
        L = v6.layout_model(n, m, k, False)
        exp = 40 if L is not None else 0
        bA, rA, alA, tA = v6.run_one(exeA, name + '_A', n, m, 2, k, R, 0)
        bB, rB, alB, tB = v6.run_one(exeB, name + '_B', n, m, 2, k, R, 0)
        if bA is None or bB is None:
            print('   %-10s %-5d %-6d %-2d EXEC FAIL A=%s B=%s' % (name, n, m, k, bA is None, bB is None))
            fails.append(name + ':exec')
            print(((tA or '') + (tB or ''))[-800:])
            continue
        eq = (bA == bB)
        ok = rB.get('ok', -1)
        nqs = rB.get('nqsum', -1)
        unw = (rB.get('unwritten0', -1), rB.get('unwritten1', -1))
        viol = rB.get('viol', -1)
        aln = len(alB)
        kw = ((k & 7) != 0)
        if aln:
            print('   %-10s %-5d %-6d %-2d @ALN32 fired %d times: %s' % (name, n, m, k, aln, sorted(set(alB))))
        if not eq:
            fails.append('%s: A != B' % name)
        if ok not in (0, 40):
            fails.append('%s: ok=%d not in {0,40}' % (name, ok))
        if unw != (0, 0):
            fails.append('%s: unwritten=%s' % (name, (unw,)))
        if viol != 0:
            fails.append('%s: viol=%d' % (name, viol))
        if aln:
            fails.append('%s: @ALN32 resid fired (%d)' % (name, aln))
        if ok == 40 and nqs != m:
            fails.append('%s: nqsum=%d != m=%d' % (name, nqs, m))
        if rA.get('nqsum', m) != m:
            fails.append('%s: A nqsum=%s != m' % (name, rA.get('nqsum')))
        # 结构性回退：模型说进不去 ⇒ 必须 ok==0；模型说进得去但内核容量不装 ⇒ 记账不判死
        cap = False
        if L is None and ok != 0:
            fails.append('%s: model says fallback but ok=%d' % (name, ok))
        if L is not None and ok == 0:
            cap = True
            n_decline += 1
        if ok == 40:
            n_exec += 1
            if kw:
                n_kw_ok += 1
            else:
                n_okw_ok += 1
        verdict = 'PASS' if (eq and ok in (0, 40) and unw == (0, 0) and viol == 0 and aln == 0
                             and (ok != 40 or nqs == m)) else 'FAIL'
        print('   %-10s %-5d %-6d %-2d %-6s %-5s %-9s %-8s %-6d %-5d %s%s'
              % (name, n, m, k, str(eq), '%d/40' % ok,
                 '%d%s' % (nqs, '=m' if nqs == m else '!=m'), '%d/%d' % unw, viol, aln, verdict,
                 '  (容量回退)' if cap else ''))
        for f in (os.path.join(OUTD, name + '_A.bin'), os.path.join(OUTD, name + '_B.bin')):
            try:
                os.remove(f)
            except OSError:
                pass

    print('\n   —— 进臂并跑完（ok=40）%d / %d shape；其中 kW %d 个、!kW %d 个；容量回退 %d 个'
          % (n_exec, len(shapes), n_kw_ok, n_okw_ok, n_decline))
    print('   —— `kW` 真进臂 >= 40：%s' % ('OK' if n_kw_ok >= 40 else 'TOO FEW (%d)' % n_kw_ok))
    if not quick and n_kw_ok < 40:
        fails.append('kW shapes with ok=40: %d < 40 (grid did not exercise kW)')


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
          '唯一变量只在 `RadiusRow64Out`%s' % (tot, '' if static_only else '；`bn=40` 语义网格 A==B、@ALN32=0'))
    if static_only:
        print('⚠️  本次是 --static：**语义网格未跑**（要跑就加 --quick 或跑全量）。')
    print('⚠️  本地门禁盲点照旧：flag 语义、32 B 对齐法则、`tiling_key_*.h` 内容、UB 越界——'
          '以及**真机 507015 是否消失，本地判不了**。')
    return 0


if __name__ == '__main__':
    sys.exit(main())
