# -*- coding: utf-8 -*-
"""`ops/radius/v2177-s5-tail3del` 门禁：静态红线 + 唯一变量审计 + 32 B 对齐证明
   + `bn=40` 语义网格（A = 出厂逐查询标量链 oracle，B = 本包向量臂）。

唯一变量（DESIGN.md §6 #2「S5 定长尾三连删」）：
  ① `op_kernel/radius.cpp` L4740–4743：`u.cOff.GetValue(sCell[s])` 进组前读一次进 `cst[]`，
     三个消费点（x 面 / y 面 / j 面）复用 ⇒ `3·nsl` → `nsl` 次 UB 标量读；
  ② 同文件 L4771：`bulk = ccnt & ~15` → `ccnt & ~7`（fp16 staging Cast 粒度 16 → 8 lane = 32 B）；
  ③ 同文件 L4818：`as = (al + 255) & ~255` → `as = al`（`al = al64` 恒 64 lane 对齐）。

判据（预登记，见包内 NOTES.md）：
  A. 4 个上传文件合计 < 390000 B、CRLF = 0、控制字符 = 0、`workspace[0] = 0`、禁用 API 命中 0；
  B. 与父包 `v2136-c2-thin-unlock` 的内核差异**只**落在上述 3 处（5 个 hunk，全部在 L4737–4818）；
  C. 32 B 对齐证明（穷举）：`as = al64` 对全部 64 对齐的 `al64` 都给出
     `as % 8 == 0`（32 B 槽宽）、`as % 32 == 0`（掩码字下标 `(tq*as)/32` 整字）、
     `nb*as = w <= pcap`、`tq*as + al <= w`；
     `bulk = ccnt & ~7` 恒 `%8 == 0`（32 B 写长）、标量尾 `< 8`、
     `dof` 按 `roundup8` 累加 ⇒ 32 B 对齐且 `dof[s]+bulk <= dof[s+1]`（不重叠）、
     staging `roundup16` ⇒ 源 `hPl[so]` 32 B 对齐且 `so+bulk <= so+need`。
  D. `bn=40` 语义网格（c3/c4/c5-like × DD2/3 × FP16 0/1 × ignSame 0/1 × 稀疏/稠密）：
     A 与 B 输出 **逐字节相同**；`ok == 40`、`Σnq == m`、`unwritten == (0,0)`、`viol == 0`；
     对齐探针 20/21（`RadiusAlnProbe`：RPAD 调用数 > 0、违约数 == 0）；
     `spOK` 臂真触发（探针 2）、批处理真触发（探针 3 / `batch_qbn`）；
     负对照：把一条 RPAD 长度改短 4 B ⇒ 探针 21 必须响（证明门有灵敏度）。

用法：
  python -X utf8 -B build/v2177_verify.py            # 全跑
  python -X utf8 -B build/v2177_verify.py --static   # 只跑 A/B/C（不编译、不执行）
  python -X utf8 -B build/v2177_verify.py --quick    # 8 个代表用例
"""
import difflib
import hashlib
import importlib.util
import io
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
PKG = 'v2177-s5-tail3del'
PARENT = 'v2136-c2-thin-unlock'
PKGDIR = os.path.join(ROOT, 'ops', 'radius', PKG)
PARDIR = os.path.join(ROOT, 'ops', 'radius', PARENT)
REL = [('op_kernel', 'radius.cpp'), ('op_kernel', 'radius_tiling.h'),
       ('op_kernel', 'tiling_key_radius.h'), ('op_host', 'radius.cpp')]
PATHS = [os.path.join(PKGDIR, s, n) for (s, n) in REL]
KERNEL, TILH, TKEY, HOST = PATHS[0], PATHS[1], PATHS[2], PATHS[3]
OUTD = os.path.join(ROOT, 'build', 'v2177_verify_out')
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

# 任务书点名的 8 条禁用 API（含 `Or<uint16_t>`）＋ `PRINTF`/`getenv`
FORBIDDEN = [
    (r'\bAnd<\s*uint8_t\s*>', 'And<uint8_t>'),
    (r'\bAnd<\s*int32_t\s*>', 'And<int32_t>'),
    (r'\bMuls<\s*int32_t\s*>', 'Muls<int32_t>'),
    (r'\bDuplicate<\s*int64_t\s*>', 'Duplicate<int64_t>'),
    (r'\bSelect\s*\(', 'Select('),
    (r'RoundMode::CAST_FLOOR', 'RoundMode::CAST_FLOOR'),
    (r'\bOr<\s*uint16_t\s*>', 'Or<uint16_t>'),
    (r'\bPRINTF\s*\(', 'PRINTF('),
    (r'\bgetenv\s*\(', 'getenv('),
]

PCAP = 4096
NMAX = {2: 1024, 3: 1728}


# ===================================================================================== A/B
def static_checks(fails):
    print('=== [v2177] 1. 静态红线（4 文件 / CRLF / 控制字符 / workspace / 禁用 API）===')
    tot = 0
    for p in PATHS:
        raw = open(p, 'rb').read()
        tot += len(raw)
        crlf = raw.count(b'\r\n')
        bare_cr = raw.count(b'\r') - crlf
        txt = raw.decode('utf-8')
        ctrl = [c for c in txt if ord(c) < 0x20 and c not in '\n\t']
        print('   %-26s %7d B  CRLF=%d  bareCR=%d  ctrl=%d  md5=%s'
              % (os.path.relpath(p, PKGDIR).replace('\\', '/'), len(raw), crlf, bare_cr,
                 len(ctrl), hashlib.md5(raw).hexdigest()))
        if crlf or bare_cr:
            fails.append('%s CRLF=%d bareCR=%d' % (p, crlf, bare_cr))
        if ctrl:
            fails.append('%s control chars=%d' % (p, len(ctrl)))
    print('   —— 4 个上传文件合计 %d B（红线 < 390000）：%s'
          % (tot, 'OK' if tot < 390000 else 'FAIL'))
    if tot >= 390000:
        fails.append('total bytes %d >= 390000' % tot)

    ws = 'currentWorkspace[0] = 0;'
    print('   —— workspace=0：%s' % ('OK' if ws in HSRC else 'MISSING'))
    if ws not in HSRC:
        fails.append('workspace[0] != 0')

    hits = []
    for pat, name in FORBIDDEN:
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
    return tot


def diff_audit(fails):
    """与父包的内核差异必须只落在 3 处改动（5 hunk）。"""
    print('\n=== [v2177] 2. 唯一变量审计（v2177 vs v2136 内核逐行）===')
    a = PSRC.split('\n')
    b = KSRC.split('\n')
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    ok_ranges = [(4737, 4744), (4759, 4759), (4767, 4767), (4783, 4783), (4814, 4814)]
    hunks, bad = [], []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == 'equal':
            continue
        hunks.append((tag, i1 + 1, i2, j1 + 1, j2))
        if not any(lo <= i1 + 1 <= hi for lo, hi in ok_ranges):
            bad.append((tag, i1 + 1, i2, j1 + 1, j2))
    print('   差异块 %d 个：%s' % (len(hunks), ' '.join(
        '%s@parL%d-%d/pkgL%d-%d' % h for h in hunks)))
    if bad:
        fails.append('diff outside the 3 allowed S5 edits: %s' % (bad,))
    if len(hunks) != 5:
        fails.append('expected exactly 5 hunks, got %d' % len(hunks))

    # 三个机制的存在性 / 旧形态不存在
    must_have = [
        'int32_t cst[28];',
        'cst[s] = u.cOff.GetValue((uint32_t)sCell[s]);',
        'const int32_t cstart = cst[s];',
        'const int32_t bulk = ccnt & ~7;',
        'const int32_t as = (al > 0u) ? (int32_t)al : 256;',
    ]
    must_gone = [
        'const int32_t bulk = ccnt & ~15;',
        'const int32_t as = (int32_t)((al + 255u) & ~255u);',
    ]
    for s in must_have:
        if s not in KSRC:
            fails.append('anchor missing: %s' % s[:60])
    for s in must_gone:
        if s in KSRC:
            fails.append('old form still present: %s' % s[:60])
    n_cst = len(re.findall(r'const int32_t cstart = cst\[s\];', KSRC))
    n_par = len(re.findall(r'const int32_t cstart = u\.cOff\.GetValue', KSRC))
    print('   —— `cst[s]` 复用点 %d（须 2：x/y 面 + j 面）/ `u.cOff.GetValue` 残留 %d（须 1：!f16s 面）'
          % (n_cst, n_par))
    if n_cst != 2:
        fails.append('cst[s] reuse sites %d != 2' % n_cst)
    if n_par != 1:
        fails.append('u.cOff.GetValue residual %d != 1' % n_par)
    # fp16 staging 组内三处 cOff 读：父包 3nsl，本包 nsl
    print('   —— fp16 staging 组内 `cOff` UB 标量读：父包 3·nsl → 本包 1·nsl')


# ===================================================================================== C
def align_proof(fails):
    print('\n=== [v2177] 3. 32 B 对齐证明（穷举全部可行 al64 / ccnt）===')
    pcap = PCAP
    n_as = 0
    bad = []
    for dd in (2, 3):
        for al64 in range(64, NMAX[dd] + 1, 64):        # al64 恒 64 对齐（L4688）
            a_s = al64 if al64 > 0 else 256              # 本包 ③ `as = al`
            if a_s % 8 != 0:
                bad.append('as=%d not 32B' % a_s)
            if a_s % 32 != 0:
                bad.append('as=%d mask-word %d not int' % (a_s, a_s // 32))
            if a_s > pcap:
                continue
            TbB = min(16, pcap // a_s)
            for nb in range(1, TbB + 1):
                w = nb * a_s
                if w > pcap:
                    bad.append('w=%d > pcap' % w)
                for tq in range(nb):
                    if tq * a_s + al64 > w:
                        bad.append('slot %d over w' % tq)
                n_as += 1
    print('   —— `as = al64`：枚举 %d 组 (dd,al64,nb)；`as%%8==0`/`as%%32==0`/`nb*as<=pcap`/'
          '`tq*as+al<=w` 违约 %d' % (n_as, len(bad)))
    fails.extend(bad[:10])

    n_cc = 0
    for ccnt in range(0, NMAX[3] + 1):
        bulk = ccnt & ~7
        if bulk % 8 != 0:
            fails.append('bulk(%d)=%d not 8' % (ccnt, bulk))
        if ccnt - bulk > 7:
            fails.append('tail(%d)=%d > 7' % (ccnt, ccnt - bulk))
        so = 0
        dof = 0
        for _ in range(4):                                # 4 个连续 run 的累加不重叠
            need = (ccnt + 15) & ~15
            nxt_dof = dof + ((ccnt + 7) & ~7)
            if dof % 8 != 0:
                fails.append('dof(%d) not 8 (32B)' % dof)
            if dof + bulk > nxt_dof:
                fails.append('cast write [%d,%d) overlaps next run @%d' % (dof, dof + bulk, nxt_dof))
            if so % 16 != 0:
                fails.append('hPl[%d] not 32B' % so)
            if so + bulk > so + need:
                fails.append('read over staging block')
            so += need
            dof = nxt_dof
            n_cc += 1
    print('   —— `bulk = ccnt & ~7`：枚举 %d 个 (ccnt, run) 组合；32 B 写长 / 尾<8 / '
          'dof 32 B 对齐 / 不越界 / staging 源 32 B 对齐：违约 %d'
          % (n_cc, len([f for f in fails if 'bulk' in f or 'dof' in f or 'tail' in f])))
    # 与父包对照：规模
    old_pad = sum(1 for al64 in range(64, 1089, 64) if ((al64 + 255) & ~255) != al64)
    print('   —— 对照父包：`as = ceil256(al)` 在 al64 ∈ [64,1088] 里 %d/%d 档有 padding'
          '（本包全为 0）；`bulk & ~15` 的标量尾 0–15 ⇒ 本包 0–7' % (old_pad, 16))


# ===================================================================================== D
def parse_probe(txt):
    rec = {}
    for ln in (txt or '').splitlines():
        if not ln.startswith('PROBE '):
            continue
        for kk in ('spok', 'nosok', 'batch', 'qs', 'aln_n', 'aln_rem'):
            mm = re.search(r'\b%s=(-?\d+)' % kk, ln)
            if mm:
                rec[kk] = int(mm.group(1))
    return rec


def run_exe(exe, name, n, m, d, k, r, f16, ign, same):
    out = os.path.join(OUTD, '%s.bin' % name)
    args = [str(n), str(m), str(d), str(k), '%.6f' % r, str(f16), str(ign), str(same), '0']
    import subprocess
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
    rec.update(parse_probe(p.stdout))
    res = [int(x) for x in re.findall(r'@ALN32 resid=(\d+)', p.stderr or '')]
    return blob, rec, res, p.stdout or ''


def semantic_grid(fails, quick=False):
    print('\n=== [v2177] 4. 编译 A（出厂逐查询标量链 = oracle）/ B（40 线程 CSR 向量臂）/ NC（对齐负对照）===')
    exeA = v6.compose('v2177_A', False, v6.DRV_CSR)
    exeB = v6.compose('v2177_B', True, v6.DRV_CSR)

    def _neg(core):
        # 把探针宏本身改成「长度 +4 B」⇒ 任何一次 RPAD 都必须让探针 21 响
        old = '#define RPAD(off, len) RadiusAlnProbe((int64_t)(off), (int64_t)(len))'
        new = '#define RPAD(off, len) RadiusAlnProbe((int64_t)(off), (int64_t)(len) + 4)'
        if core.count(old) != 1:
            raise SystemExit('negctl anchor count=%d' % core.count(old))
        return core.replace(old, new, 1)

    exeN = v6.compose('v2177_NC', True, v6.DRV_CSR, kpatch=_neg)

    # c3/c4/c5-like：m 取判题量级（单批、40 核）
    FAMS = [('c3', 6000, 4096), ('c4', 16384, 5120), ('c5', 8192, 5120)]
    K = 64
    combos = []
    for (fam, n, m) in FAMS:
        for dd in (2, 3):
            for f16 in (0, 1):
                for ign in (0, 1):
                    for r in (0.126, 0.8):      # 稀疏 / 稠密（两者都仍在 CSR 臂容量内）
                        combos.append((fam, n, m, dd, f16, ign, r))
    # 超额稠密（r=2.0）：池必然装不下 ⇒ 结构性回退，验「回退路径逐字节不变」
    for (fam, n, m) in (('c3', 6000, 4096), ('c4', 16384, 5120)):
        for dd in (2, 3):
            for f16 in (0, 1):
                combos.append((fam, n, m, dd, f16, 0, 2.0))
    if quick:
        combos = [c for c in combos
                  if (c[3] == 2 and c[4] == 0 and c[5] == 0)
                  or (c[3] == 3 and c[4] == 1 and c[5] == 1)]

    print('\n=== [v2177] 5. `bn=40` 语义网格：A==B 逐字节 + ok/Σnq/unwritten/viol + 探针 ===')
    print('   %-22s %-6s %-2s %-3s %-2s %-5s %-6s %-5s %-6s %-8s %-4s %-5s %-5s %-5s %-4s %s'
          % ('case', 'm', 'DD', 'f16', 'ig', 'r', 'A==B', 'ok', 'nqsum', 'unwr', 'viol',
             'aln_n', 'aln_x', 'spok', 'qs', 'verdict'))
    n_exec = 0
    n_spok = 0
    n_batch = 0
    n_f16 = 0
    n_qs = 0
    for (fam, n, m, dd, f16, ign, r) in combos:
        name = '%s-n%d-m%d-d%d-f%d-i%d-r%s' % (fam, n, m, dd, f16, ign,
                                               ('%.0f' % (r * 1000)))
        bA, rA, _, tA = run_exe(exeA, name + '_A', n, m, dd, K, r, f16, ign, ign)
        bB, rB, resB, tB = run_exe(exeB, name + '_B', n, m, dd, K, r, f16, ign, ign)
        if bA is None or bB is None:
            print('   %-18s EXEC FAIL A=%s B=%s' % (name, bA is None, bB is None))
            print(((tA or '') + (tB or ''))[-900:])
            fails.append(name + ':exec')
            continue
        eq = (bA == bB)
        ok = rB.get('ok', -1)
        nqs = rB.get('nqsum', -1)
        unw = (rB.get('unwritten0', -1), rB.get('unwritten1', -1))
        viol = rB.get('viol', -1)
        aln_n = rB.get('aln_n', -1)
        aln_x = rB.get('aln_rem', -1)
        spok = rB.get('spok', -1)
        batch = rB.get('batch', -1)
        qs = rB.get('qs', -1)
        fb = (r >= 1.5)                      # 超额稠密：池装不下 ⇒ 允许结构性回退
        if not eq:
            fails.append('%s: A != B' % name)
        if rA.get('nqsum', m) != m:
            fails.append('%s: A nqsum=%s != m' % (name, rA.get('nqsum')))
        if ok != 40:
            if fb and ok == 0:
                pass
            else:
                fails.append('%s: ok=%d != 40（CSR 臂没跑满 ⇒ 该 shape 未验到本机制）' % (name, ok))
        else:
            n_exec += 1
        if nqs != m:
            fails.append('%s: nqsum=%d != m=%d' % (name, nqs, m))
        if unw != (0, 0):
            fails.append('%s: unwritten=%s' % (name, (unw,)))
        if viol != 0:
            fails.append('%s: viol=%d' % (name, viol))
        if ok == 40:
            if aln_n <= 0:
                fails.append('%s: 对齐探针未触发（aln_n=%d）' % (name, aln_n))
            if aln_x != 0:
                fails.append('%s: 对齐违约 aln_rem=%d' % (name, aln_x))
        if spok > 0:
            n_spok += 1
        if batch > 0:
            n_batch += 1
        if qs > 0:
            n_qs += 1
        if f16:
            n_f16 += 1
        verdict = 'PASS' if (eq and (ok == 40 or (fb and ok == 0)) and nqs == m
                             and unw == (0, 0) and viol == 0
                             and (ok != 40 or (aln_n > 0 and aln_x == 0))) else 'FAIL'
        print('   %-22s %-6d %-2d %-3d %-2d %-5s %-6s %-5s %-6s %-8s %-4d %-5d %-5d %-5d %-4d %s%s'
              % (name, m, dd, f16, ign, ('%.3f' % r), str(eq), '%d/40' % ok, nqs,
                 '%d/%d' % unw, viol, aln_n, aln_x, spok, qs, verdict,
                 '  (结构回退)' if (fb and ok == 0) else ''))
        for f in (os.path.join(OUTD, name + '_A.bin'), os.path.join(OUTD, name + '_B.bin')):
            try:
                os.remove(f)
            except OSError:
                pass

    print('\n   —— 进臂并跑满（ok=40）%d / %d 例；`spOK` 臂 %d 例；`!spOK` 臂 %d 例；'
          '批处理 %d 例；`qsArm` 进入 %d 例；fp16 档 %d 例'
          % (n_exec, len(combos), n_spok, len(combos) - n_spok, n_batch, n_qs, n_f16))
    n_arm = len([c for c in combos if c[6] < 1.5])
    if n_exec != n_arm:
        fails.append('ok==40 only %d/%d arm shapes' % (n_exec, n_arm))
    if n_spok == 0:
        fails.append('spOK arm never exercised')
    if n_batch == 0:
        fails.append('batch (nb>1) never exercised')
    if n_f16 == 0:
        fails.append('fp16 path never exercised')
    if n_qs == 0:
        fails.append('qsArm (probe 6) never entered')

    # 负对照：RPAD 长度 −4 B ⇒ 探针 21 必须响
    print('\n=== [v2177] 6. 对齐负对照（RPAD 长度 −4 B ⇒ 探针 21 必须响）===')
    bN, rN, _, tN = run_exe(exeN, 'nc', FAMS[0][1], FAMS[0][2], 2, K, 0.126, 0, 0, 0)
    if bN is None:
        print('   NC EXEC FAIL')
        fails.append('negctl exec')
    else:
        ax = rN.get('aln_rem', -1)
        print('   NC ok=%d aln_n=%d aln_rem=%d（aln_rem 须 > 0；NC 不与 A 比字节）'
              % (rN.get('ok', -1), rN.get('aln_n', -1), ax))
        if ax <= 0:
            fails.append('negctl: alignment probe silent (aln_rem=%d) => 门无灵敏度' % ax)


def main():
    quick = '--quick' in sys.argv
    static_only = '--static' in sys.argv
    fails = []
    tot = static_checks(fails)
    diff_audit(fails)
    align_proof(fails)
    if not static_only:
        semantic_grid(fails, quick=quick)
    print('\n' + '=' * 78)
    if fails:
        print('RESULT: FAIL（%d 项）' % len(fails))
        for f in fails:
            print('  - %s' % f)
        return 1
    print('RESULT: PASS —— 4 文件 %d B < 390000；CRLF/控制字符/禁用 API = 0；'
          '唯一变量 = S5 三连删（5 hunk）；32 B 对齐穷举 0 违约%s'
          % (tot, '' if static_only else '；`bn=40` A==B、ok=40、aln_rem=0、负对照响'))
    if static_only:
        print('⚠️  本次是 --static：语义网格未跑。')
    print('⚠️  本地门禁盲点：flag 语义、真机 507035、`tiling_key_*.h` 内容、UB 越界 —— 本地判不了。')
    return 0


if __name__ == '__main__':
    sys.exit(main())
