# -*- coding: utf-8 -*-
"""`ops/radius/v2179-c6-bisect-s3` 门禁：静态红线 + 唯一变量审计 + `kW` 提前返回语义网格。

唯一变量：`op_kernel/radius.cpp` 在 `[v2173]` L4586 `PipeBarrier<PIPE_ALL>();` 之后、
阶段 4 之前插入 `if (kW) { return true; }`（单 hunk、只增 9 行、不删一行）。

判据（预登记，见包内 NOTES.md §4）：
  A. 4 个上传文件合计 < 390000 B、CRLF = 0、控制字符 = 0、`currentWorkspace[0] = 0;`、
     禁用 API 命中 0、`(float)(<unsigned>)` 强转 0；
  B. 与父包 `v2173-c6-bisect` 的内核差异 = **1 个 insert hunk**，位置仅在 L4588 之前，
     且插入文本含 `if (kW) { return true; }` 恰好 1 次；`DataCopyPad`/`RPAD`/`PipeBarrier<PIPE_ALL>`
     /`syncAll(` 计数相对父包 **±0**（没有碰任何既有语句）；
  C. 语义网格（hostsim，`bn=40` 判题拓扑）：
     - `!kW` 形：内核臂输出与出厂标量链 **逐字节相同**、`unwritten=(0,0)`、`viol=0`、
       `ok` 与布局模型一致、`ok==40 ⇒ Σnq == m`；
     - `kW` 形：与**变异体**（`if (kW)` → `if (true)`，即"无条件提前返回"）的输出**逐字节相同**、
       `unwritten` 与变异体一致且 ≠ (0,0)、`ok==40`、`Σnq == m`、`viol == 0`
       ⇒ 证明闸**恰好在 `kW` 上生效、生效点位于阶段 2 之后 / 阶段 4 之前**，且提前返回不产生越界。

用法：
  python -X utf8 -B build/v2179_verify.py            # 全跑
  python -X utf8 -B build/v2179_verify.py --quick    # 4 个代表形（k=7/8/31/32 × n=4096）
  python -X utf8 -B build/v2179_verify.py --static   # 只跑 A/B（不编译、不执行）
"""
import difflib
import hashlib
import importlib.util
import io
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
PKG = 'v2179-c6-bisect-s3'
PARENT = 'v2173-c6-bisect'
PKGDIR = os.path.join(ROOT, 'ops', 'radius', PKG)
PARDIR = os.path.join(ROOT, 'ops', 'radius', PARENT)
REL = [('op_kernel', 'radius.cpp'), ('op_kernel', 'radius_tiling.h'),
       ('op_kernel', 'tiling_key_radius.h'), ('op_host', 'radius.cpp')]
PATHS = [os.path.join(PKGDIR, s, n) for (s, n) in REL]
KERNEL, TILH, TKEY, HOST = PATHS[0], PATHS[1], PATHS[2], PATHS[3]
OUTD = os.path.join(ROOT, 'build', 'v2179_verify_out')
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

GATE = 'if (kW) { return true; }'
FORBIDDEN = v6.FORBIDDEN[:-1]
BANNED = [(r'\bPRINTF\s*\(', 'PRINTF('), (r'\bgetenv\s*\(', 'getenv(')]
# 父包 L4586 的 `PipeBarrier<PIPE_ALL>();` 之后、阶段 4 注释之前 = 插入点
GATE_LINE = 4588          # 子包：闸插在父包 L4588（阶段 4 头注释）之前
KS = [3, 7, 8, 11, 12, 31, 32, 63, 64]
NS = [4096, 8192]
BIG = [('kw-11-n8192-m52028', 8192, 52028, 11), ('kw-9-n8192-m8000', 8192, 8000, 9),
       ('kw-31-n8192-m2115', 8192, 2115, 31)]


# ===================================================================================== A
def static_checks(fails):
    print('=== [v2179] 1. 静态红线（4 文件 / CRLF / workspace / 禁用 API）===')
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
    print('   —— `%s` 出现 %d 次（须 1）' % (GATE, ng))
    if ng != 1:
        fails.append('gate count %d != 1' % ng)
    return tot


# ===================================================================================== B
def diff_audit(fails):
    print('\n=== [v2179] 2. 唯一变量审计（v2179 vs v2173 内核逐行）===')
    a = PSRC.split('\n')
    b = KSRC.split('\n')
    ops = [x for x in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if x[0] != 'equal']
    print('   差异块 %d 个（期望 1）' % len(ops))
    for tag, i1, i2, j1, j2 in ops:
        print('     %s v2173 L%d-%d → v2179 L%d-%d（+%d 行）' % (tag, i1 + 1, i2, j1 + 1, j2, j2 - j1))
        for ln in b[j1:j2]:
            print('       + ' + ln)
    if len(ops) != 1:
        fails.append('diff hunks %d != 1' % len(ops))
    if ops:
        tag, i1, i2, j1, j2 = ops[0]
        if tag != 'insert':
            fails.append('diff is not a pure insert (%s)' % tag)
        if not (GATE_LINE - 2 <= i1 + 1 <= GATE_LINE + 2):
            fails.append('insert at v2173 L%d, expected near L%d' % (i1 + 1, GATE_LINE))
        if GATE not in '\n'.join(b[j1:j2]):
            fails.append('inserted block does not contain the gate statement')
        if j2 - j1 != 9:
            fails.append('inserted %d lines, expected 9' % (j2 - j1))
    for pat in (r'DataCopyPad\(', r'RPAD\(', r'PipeBarrier<PIPE_ALL>\(\)', r'syncAll\(',
                r'RadiusCsrPrefixVec<DD>\('):
        d = len(re.findall(pat, KSRC)) - len(re.findall(pat, PSRC))
        print('   相对父包 `%s` %+d' % (pat.rstrip('\\('), d))
        if d != 0:
            fails.append('existing statement count changed: %s %+d' % (pat, d))
    # 闸必须在 `syncAll(); // #2`（阶段 2 末）之后、阶段 4 头注释之前
    i_gate = next(i for i, ln in enumerate(b) if GATE in ln)
    i_s4 = next(i for i, ln in enumerate(b) if '阶段 4：点重排' in ln)
    i_s2 = next(i for i, ln in enumerate(b) if '// #2' in ln and 'syncAll' in ln)
    print('   行序：阶段 2 末 `syncAll #2` L%d < 闸 L%d < 阶段 4 头 L%d ⇒ %s'
          % (i_s2 + 1, i_gate + 1, i_s4 + 1, 'OK' if i_s2 < i_gate < i_s4 else 'BAD'))
    if not (i_s2 < i_gate < i_s4):
        fails.append('gate not between sync#2 and stage 4')


# ===================================================================================== C
def mutant(core):
    """变异体：无条件提前返回（只用来给 `kW` 形的"什么都没写"取参照值）。"""
    if core.count(GATE) != 1:
        raise SystemExit('mutant anchor count=%d' % core.count(GATE))
    return core.replace(GATE, 'if (true) { return true; }')


def semantic_grid(fails, quick=False):
    print('\n=== [v2179] 3. 编译 A（出厂标量链）/ B（本包向量臂）/ M（变异体）===')
    exeA = v6.compose('v2179_A', False, v6.DRV_CSR)
    exeB = v6.compose('v2179_B', True, v6.DRV_CSR)
    exeM = v6.compose('v2179_M', True, v6.DRV_CSR, kpatch=mutant)

    cases = []
    for k in KS:
        m = max(2048, 65536 // k)
        for n in NS:
            cases.append(('k%d-n%d' % (k, n), n, m, k))
    if quick:
        keep = {'k7-n4096', 'k8-n4096', 'k31-n4096', 'k32-n4096'}
        cases = [c for c in cases if c[0] in keep]
    big = [] if quick else BIG

    print('\n=== [v2179] 4. `bn=40` 语义网格：`!kW` A==B / `kW` B==M ===')
    print('   %-18s %-5s %-6s %-2s %-4s %-5s %-4s %-6s %-9s %-5s %-6s %s'
          % ('case', 'n', 'm', 'k', 'kW', 'ok', 'A==B', 'B==M', 'unwritten', 'viol', 'nqsum', 'verdict'))
    n_kw = n_okw = 0
    for (name, n, m, k) in cases:
        L = v6.layout_model(n, m, k, False)
        kw = ((k & 7) != 0)
        bA, rA, alA, tA = v6.run_one(exeA, name + '_A', n, m, 2, k, 0.126, 0)
        bB, rB, alB, tB = v6.run_one(exeB, name + '_B', n, m, 2, k, 0.126, 0)
        if bA is None or bB is None:
            print('   %-18s %-5d %-6d %-2d EXEC FAIL A=%s B=%s' % (name, n, m, k, bA is None, bB is None))
            fails.append(name + ':exec')
            print(((tA or '') + (tB or ''))[-600:])
            continue
        ok = rB.get('ok', -1)
        nqs = rB.get('nqsum', -1)
        unw = (rB.get('unwritten0', -1), rB.get('unwritten1', -1))
        viol = rB.get('viol', -1)
        eqAB = (bA == bB)
        eqBM = '-'
        probs = []
        if alB:
            probs.append('@ALN32 resid %d' % len(alB))
        if viol != 0:
            probs.append('viol=%d' % viol)
        if ok not in (0, 40):
            probs.append('ok=%d not in {0,40}' % ok)
        if L is None and ok != 0:
            probs.append('model=FALLBACK but ok=%d' % ok)
        if ok == 40 and nqs != m:
            probs.append('nqsum=%d != m=%d' % (nqs, m))
        if kw:
            n_kw += 1
            bM, rM, alM, tM = v6.run_one(exeM, name + '_M', n, m, 2, k, 0.126, 0)
            if bM is None:
                probs.append('mutant exec fail')
            else:
                eqBM = (bB == bM)
                unwM = (rM.get('unwritten0', -1), rM.get('unwritten1', -1))
                if not eqBM:
                    probs.append('kW: B != M (闸没生效 / 阶段 4 仍执行)')
                if unw != unwM:
                    probs.append('kW: unwritten %s != mutant %s' % (unw, unwM))
                if unw == (0, 0):
                    probs.append('kW: unwritten=(0,0) ⇒ 提前返回未生效')
        else:
            n_okw += 1
            if not eqAB:
                probs.append('!kW: A != B')
            if unw != (0, 0):
                probs.append('!kW: unwritten=%s' % (unw,))
            if rA.get('nqsum', m) != m:
                probs.append('!kW: A nqsum=%s != m' % rA.get('nqsum'))
        fails.extend('%s: %s' % (name, p) for p in probs)
        print('   %-18s %-5d %-6d %-2d %-4s %-5d %-4s %-6s %-9s %-5d %-6d %s'
              % (name, n, m, k, 'kW' if kw else '!kW', ok, eqAB, eqBM, unw, viol, nqs,
                 'OK' if not probs else 'FAIL:' + ';'.join(probs)))

    for (name, n, m, k) in big:
        L = v6.layout_model(n, m, k, False)
        bB, rB, alB, tB = v6.run_one(exeB, name + '_B', n, m, 2, k, 0.126, 0)
        bM, rM, alM, tM = v6.run_one(exeM, name + '_M', n, m, 2, k, 0.126, 0)
        if bB is None or bM is None:
            fails.append(name + ':exec')
            print('   %-18s EXEC FAIL' % name)
            continue
        ok, nqs = rB.get('ok', -1), rB.get('nqsum', -1)
        unw = (rB.get('unwritten0', -1), rB.get('unwritten1', -1))
        probs = []
        if bB != bM:
            probs.append('B != M')
        if unw != (rM.get('unwritten0', -1), rM.get('unwritten1', -1)):
            probs.append('unwritten mismatch')
        if ok != 40:
            probs.append('ok=%d' % ok)
        if nqs != m:
            probs.append('nqsum=%d != m=%d' % (nqs, m))
        if rB.get('viol', -1) != 0:
            probs.append('viol=%d' % rB.get('viol', -1))
        if L is None:
            probs.append('model=FALLBACK')
        fails.extend('%s: %s' % (name, p) for p in probs)
        print('   %-18s %-5d %-6d %-2d %-4s %-5d %-4s %-6s %-9s %-5d %-6d %s'
              % (name, n, m, k, 'kW', ok, '-', bB == bM, unw, rB.get('viol', -1), nqs,
                 'OK' if not probs else 'FAIL:' + ';'.join(probs)))
    print('   —— `kW` 形 %d 个（闸生效，B==M）、`!kW` 形 %d 个（逐字节 A==B）' % (n_kw, n_okw))
    if n_kw < 4:
        fails.append('too few kW shapes exercised (%d)' % n_kw)
    if n_okw < 4:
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
          '唯一变量 = 单个 insert hunk（9 行）；%s'
          % (tot, '静态' if static_only else '`kW` 闸生效（B==M）、`!kW` 逐字节未变（A==B）'))
    if static_only:
        print('⚠️  本次是 --static：语义网格未跑。')
    print('⚠️  本地门禁盲点：flag 语义、真机 507015/507035、`tiling_key_*.h` 内容、UB 越界 —— 本地判不了。')
    return 0


if __name__ == '__main__':
    sys.exit(main())
