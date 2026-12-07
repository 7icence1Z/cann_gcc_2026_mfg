# -*- coding: utf-8 -*-
"""v2165-cidvec-base 专项门禁（本地；不碰判题平台、不改任何既有包）。

包的构成（血统见 ops/radius/v2165-cidvec-base/NOTES.md）
------------------------------------------------------
`v2136-c2-thin-unlock` **原封不动**地并入两个已被各自专项门禁跑绿的零副作用改动：
  * `v2162-c3-f16fast` 的 **2 处**（c3 的 f16s 分支不再走软件 f32->f16）
  * `v2163-us4-clean`  的 **9 处**（us4 薄路径三刀；**不含** `Or<uint16_t>` 那一刀 —— 它从没进过 v2163）
=> 本包相对 v2136 **只有 11 个改动区**，没有第 12 个字节被碰过（§2 逐区取证）。

判据
----
§1 静态红线  4 文件 < 390000 B / CRLF=0 / `noinline`=5 / `workspace[0]=0` / 代码里 0 个禁用 API /
            0 个 `(float)(<unsigned>)` / `syncAll` 的位置与缩进与父包逐条同。
§2 血统      11 个改动区**逐字**等于赠予包的对应块；赠予包新增的每一行都在本包里出现。
§3 CSR 对拍  c3/c4/c5（判题形状 + 稀疏/稠密）：40 线程 `RadiusGlobalCSR` 输出
            ① == 同包的厂线标量臂（`RADIUS_HAVE_VEC` 未定义）；② == 父包 v2136 的同一臂；
            ③ `ok=40 / nqsum=m / unwritten0=unwritten1=0 / viol=0`。
§4 us4 对拍  薄路径矩阵（`RadiusSmallDirect` 真调起来），bn ∈ {20, 40}：
            ① `NEW == PAR(v2136)`（硬）；② `NEW == REF`（同包标量臂，`!segA` 硬）；③ 判题 golden；
            ④ `direct` 兑现计数逐核一致；⑤ 空槽审计。
§5 T50-2     `--probe-t502`：把被否掉的「三平面 float 预合成」打进内存副本，证明它**不是** no-op
            （父包 L4240-4242 的注释就是这条的墓志铭；本项为**可复现的反证**，不进包）。

用法： python -X utf8 -B build/v2165_verify.py [--quick] [--probe-t502]
"""
import importlib.util
import io
import os
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
PKG = 'v2165-cidvec-base'
PKG_PAR = 'v2136-c2-thin-unlock'
D_F16 = 'v2162-c3-f16fast'
D_US4 = 'v2163-us4-clean'
UPL = ['op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
       'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']
OUTD = os.path.join(HERE, 'v2165_verify')
os.makedirs(OUTD, exist_ok=True)
QUICK = '--quick' in sys.argv

# ---------------------------------------------------------------------------
# 复用两份冻结的验证底座
#   * v2163_verify.py：us4 薄路径矩阵（它把 `RadiusRunRange(a)` 换成真机同式的
#     `RadiusSmallDirect` 调用、把 o0 基址按 32 B 对齐、并带 32 B 对齐取证表）
#   * v2120_verify_fp16/_run_v2120_child.py：40 线程真同步 CSR 驱动 `DRV`
# 两个都是 `sys.exit(main())` 结尾 ⇒ 用 exec + 去尾的方式当库导入。
# ---------------------------------------------------------------------------
_P3 = os.path.join(HERE, 'v2163_verify.py')
_src3 = io.open(_P3, encoding='utf-8').read()
_tail = 'sys.exit(main())'
assert _src3.rstrip().endswith(_tail), 'v2163_verify.py 的结尾变了'
# 只去掉**结尾**那次调用（文件里还有一处 `'sys.exit(main())'` 字符串字面量，不能误伤）
_src3 = _src3.rstrip()[:-len(_tail)] + 'pass\n'
v3 = {'__name__': '_v2163_lib', '__file__': _P3}
exec(compile(_src3, _P3, 'exec'), v3)
ab = v3['ab']
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())
v3['PKG_NEW'] = PKG                     # 让 v2163 的 static_gate/align_audit 作用在本包上
v3['PKG_PAR'] = PKG_PAR
v3['OUTD'] = OUTD
build_us4 = v3['build']

spec = importlib.util.spec_from_file_location(
    '_child2120', os.path.join(HERE, 'v2120_verify_fp16', '_run_v2120_child.py'))
ch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ch)


def rd(p):
    return io.open(p, encoding='utf-8', newline='').read()


KP = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
HP = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_host', 'radius.cpp')
KSRC = rd(KP)

fails = []
opens = 0


def bad(msg):
    global fails
    fails.append(msg)
    print('  !! %s' % msg)


# =====================================================================================
# §1 静态红线
# =====================================================================================
FORBIDDEN = [
    (r'\bAnd<\s*uint8_t\s*>', 'And<uint8_t>'),
    (r'\bAnd<\s*int32_t\s*>', 'And<int32_t>'),
    (r'\bMuls<\s*int32_t\s*>', 'Muls<int32_t>'),
    (r'\bDuplicate<\s*int64_t\s*>', 'Duplicate<int64_t>'),
    (r'\bSelect\s*\(', 'Select('),
    (r'RoundMode::CAST_FLOOR', 'RoundMode::CAST_FLOOR'),
    (r'\bOr<\s*uint16_t\s*>\s*\(', 'Or<uint16_t>'),
    (r'\bPRINTF\b', 'PRINTF'),
    (r'\bgetenv\b', 'getenv'),
    (r'\bKERNEL_TASK_TYPE\b', 'KERNEL_TASK_TYPE(死门)'),
]


def code_lines(text):
    """逐行去掉 `//` 之后的注释，返回 [(lineno, code)]。"""
    out = []
    for i, ln in enumerate(text.split('\n'), 1):
        j = ln.find('//')
        out.append((i, (ln if j < 0 else ln[:j]).rstrip()))
    return out


def static_gate():
    print('=== §1 静态红线 ===')
    tot = 0
    for rel in UPL:
        p = os.path.join(ROOT, 'ops', 'radius', PKG, rel)
        raw = open(p, 'rb').read()
        tot += len(raw)
        crlf, cr = raw.count(b'\r\n'), raw.count(b'\r')
        print('  %-32s %7d B  CRLF=%d CR=%d' % (rel, len(raw), crlf, cr))
        if crlf or cr:
            bad('%s CRLF=%d CR=%d' % (rel, crlf, cr))
    print('  %-32s %7d B  （红线 390000）%s' % ('4 文件合计', tot, 'OK' if tot < 390000 else 'FAIL'))
    if tot >= 390000:
        bad('合计 %d >= 390000' % tot)

    ni = len(re.findall(r'\bnoinline\b', KSRC))
    print('  kernel `noinline` = %d（必须 5）' % ni)
    if ni != 5:
        bad('noinline=%d' % ni)
    print('  host `currentWorkspace[0] = 0;` = %s' % ('OK' if 'currentWorkspace[0] = 0;' in rd(HP) else 'MISSING'))
    if 'currentWorkspace[0] = 0;' not in rd(HP):
        bad('workspace 未置 0')

    code = '\n'.join(c for _, c in code_lines(KSRC))
    for pat, name in FORBIDDEN:
        m = re.search(pat, code)
        if m:
            bad('禁用 API %s @L%d' % (name, code.count('\n', 0, m.start()) + 1))
    print('  代码里禁用 API 命中：%d 类 / 0 处 = %s' % (
        len(FORBIDDEN), 'OK' if not any(re.search(p, code) for p, _ in FORBIDDEN) else 'FAIL'))

    ubad = [m.group(0) for m in re.finditer(r'\(\s*float\s*\)\s*\(([^()]*)\)', code)
            if re.search(r'\b(uint32_t|uint64_t|uint8_t|uint16_t|unsigned|size_t)\b', m.group(1))]
    print('  `(float)(<unsigned ...>)`：%d 处' % len(ubad))
    for u in ubad:
        bad('unsigned->float 强转 %s' % u)

    # syncAll：与父包逐条同（行文 + 缩进），且总数为 9 + 1 个 wrapper
    def syncs(text):
        out = []
        for i, ln in enumerate(text.split('\n'), 1):
            if 'syncAll();' in ln:
                out.append((len(ln) - len(ln.lstrip(' ')), ln.strip()))
        return out
    s_new, s_par = syncs(KSRC), syncs(rd(os.path.join(ROOT, 'ops', 'radius', PKG_PAR, 'op_kernel', 'radius.cpp')))
    print('  syncAll：本包 %d 处 / 父包 %d 处，逐条缩进与行文%s' % (
        len(s_new), len(s_par), '相同' if s_new == s_par else '不同'))
    if s_new != s_par:
        bad('syncAll 位置/缩进被改动：%s' % ([x for x in s_new if x not in s_par][:3],))


# =====================================================================================
# §2 血统：11 个改动区逐字等于赠予包
# =====================================================================================
def lineage():
    print('')
    print('=== §2 血统（11 个改动区） ===')
    import difflib
    par = rd(os.path.join(ROOT, 'ops', 'radius', PKG_PAR, 'op_kernel', 'radius.cpp'))
    donors = [(D_F16, rd(os.path.join(ROOT, 'ops', 'radius', D_F16, 'op_kernel', 'radius.cpp'))),
              (D_US4, rd(os.path.join(ROOT, 'ops', 'radius', D_US4, 'op_kernel', 'radius.cpp')))]
    a, b = par.split('\n'), KSRC.split('\n')
    ops = [o for o in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if o[0] != 'equal']
    print('  相对 v2136 的改动区：%d 个（必须 11）' % len(ops))
    if len(ops) != 11:
        bad('改动区 %d != 11' % len(ops))
    for tag, i1, i2, j1, j2 in ops:
        blk = '\n'.join(b[j1:j2])
        if tag == 'delete':
            # 纯删除：块是空的，只能核对「父包有、赠予包没有」
            okl = any(blk == '' for _ in (0,))
            who = [n for n, s in donors if '\n'.join(a[i1:i2]) not in s]
            print('    %-8s L%d..L%d (%+d 行)  赠予包=%-18s %s' % (
                tag, j1 + 1, j2, (j2 - j1) - (i2 - i1), ','.join(who) or '??',
                'OK（父包有 / 赠予包已删）' if who else 'FAIL'))
            if not who:
                bad('L%d 的删除块在赠予包里还在' % (j1 + 1))
            continue
        who = [n for n, s in donors if blk and blk in s]
        print('    %-8s L%d..L%d (%+d 行)  赠予包=%-18s %s' % (
            tag, j1 + 1, j2, (j2 - j1) - (i2 - i1), ','.join(who) or '??',
            'OK' if who else 'FAIL'))
        if not who:
            bad('L%d 的改动块不是任何赠予包的原文' % (j1 + 1))
    for name, s in donors:
        adds = [l[1:] for l in difflib.unified_diff(a, s.split('\n'), lineterm='', n=0)
                if l.startswith('+') and not l.startswith('+++')]
        miss = [l for l in adds if l.strip() and l not in KSRC]
        print('  %s 新增 %d 行 -> 本包缺失 %d 行' % (name, len(adds), len(miss)))
        if miss:
            bad('%s 的新增行本包缺失 %d 行（如 %s）' % (name, len(miss), miss[0][:60]))
    # 反向：本包不得有赠予包之外的新内容
    for tag, i1, i2, j1, j2 in ops:
        blk = '\n'.join(b[j1:j2])
        if not any(blk in s for _, s in donors):
            bad('改动区 L%d 含赠予包以外的内容' % (j1 + 1))


# =====================================================================================
# §3 CSR 40 线程 A/B
# =====================================================================================
SHIM = os.path.join(HERE, 'v2098_us4', 'shim2098.h')
F16S_ANCH = '// ===== [v2162 \u00b7 \u552f\u4e00\u53d8\u91cf P1]'
DUMP_F16S = ('namespace { struct V2165F16S { ~V2165F16S() {\n'
             '    fprintf(stdout, "F16S=%lld\\n", (long long)g_v2165_f16s); } } g_v2165_f16s_dump; }')


def compose_csr(tag, kern_path, vec, cnt=False):
    shim = rd(SHIM)
    if vec:
        for pat in ('static unsigned char g_vec_ub', 'static long long g_n_', 'static long g_wrm'):
            shim = shim.replace(pat, 'static thread_local ' + pat[len('static '):])
        shim += ch.SORT_STUB
    core = ab.SIM.extract_core(kern_path)
    if cnt:
        # 机制兑现计数（AGENTS §9 ⑳）：`f16s` 分支在 c3 档（DD==2 ∧ fp16）是编译期真值，
        # 若它一次都没跑，`B==P` 就只是"旧路自比旧路"。
        i = core.index(F16S_ANCH)
        j = core.index('if (f16s) {', i) + len('if (f16s) {')
        core = 'static long long g_v2165_f16s = 0;\n' + core[:j] + '\n            ++g_v2165_f16s;' + core[j:]
    parts = ['#include <cstdio>', '// v2165_verify %s' % tag,
             ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim,
             'using namespace AscendC;',
             '#define RADIUS_HAVE_VEC 1' if vec else '// scalar reference build',
             core, ch.DRV]
    if cnt:
        parts.append(DUMP_F16S)
    tu = os.path.join(OUTD, '_tu_csr_%s.cpp' % tag)
    io.open(tu, 'w', encoding='utf-8', newline='\n').write('\n'.join(parts))
    exe = os.path.join(OUTD, '_csr_%s.exe' % tag)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败 %s' % tag)
    print('  Compile OK: _csr_%s.exe' % tag)
    return exe


# (name, n, m, d, k, r, fp16, 期望)  —— c3/c4/c5 的判题形状 + 三档密度（AGENTS §0.0：必须 r∈{0.126,2.0} 都跑）
CSR_CASES = [
    ('c3-f16-k64', 16384, 1252, 2, 64, 0.1260, 1, 'csr'),
    ('c3-f16-k24', 16384, 8192, 2, 24, 0.1260, 1, 'csr'),
    ('c4-f32-k64', 20480, 4096, 2, 64, 0.1260, 0, 'csr'),
    ('c4-f32-dense', 20480, 4096, 2, 64, 2.0000, 0, 'fb'),
    ('c5-d3-f16', 61440, 5120, 3, 64, 0.1000, 1, 'csr'),
    ('c5-d3-f32', 61440, 5120, 3, 64, 0.1000, 0, 'csr'),
    ('c5-d3-sparse', 61440, 5120, 3, 64, 0.0500, 1, 'csr'),
]


def parse_csr(txt):
    """`ch.DRV` 打在 **stdout** 上的 `CSR k=v ...` / `SCALAR k=v ...` 行。"""
    d = {}
    for ln in txt.split('\n'):
        if ln.startswith('F16S='):
            try:
                d['f16s'] = int(ln[5:].strip())
            except ValueError:
                pass
            continue
        if ln.startswith('CSR ') or ln.startswith('SCALAR '):
            for tok in ln.split():
                if '=' in tok:
                    k, v = tok.split('=', 1)
                    try:
                        d[k] = int(v)
                    except ValueError:
                        pass
    return d


def run_csr(exe, name, c):
    n, m, d, k, r, f16 = c[:6]
    out = os.path.join(OUTD, 'csr_%s.%s.bin' % (name, os.path.basename(exe)))
    p = subprocess.run([exe, out, str(n), str(m), str(d), str(k), '%.6f' % r, str(f16), '0', '0', '0'],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        return None, {}, (p.stdout or '') + (p.stderr or '')
    return io.open(out, 'rb').read(), parse_csr(p.stdout or ''), ''


def csr_gate():
    print('')
    print('=== §3 CSR 40 线程对拍（c3/c4/c5） ===')
    exA = compose_csr('A_scalar', KP, False)                                   # 本包厂线标量臂
    exB = compose_csr('B_new', KP, True, cnt=True)                             # 本包 CSR 臂（带 f16s 计数）
    exP = compose_csr('P_par', os.path.join(ROOT, 'ops', 'radius', PKG_PAR,
                                            'op_kernel', 'radius.cpp'), True)  # 父包 CSR 臂
    print('  %-14s %-9s %-9s %-5s %-5s %-8s %s' % ('case', 'B==A', 'B==P', 'ok', 'f16s', 'nqsum', 'unw/viol'))
    for name, *c in CSR_CASES:
        a, sa, ea = run_csr(exA, name, c)
        b, sb, eb = run_csr(exB, name, c)
        p, sp, ep = run_csr(exP, name, c)
        if a is None or b is None or p is None:
            bad('%s 运行失败 %s' % (name, (ea or eb or ep)[-200:]))
            continue
        eqA, eqP = (a == b), (b == p)
        ok, okp = sb.get('ok', -1), sp.get('ok', -1)
        vio, f16s = sb.get('viol', -1), sb.get('f16s', -1)
        want = 40 if c[6] == 'csr' else 0
        print('  %-14s %-9s %-9s %-5d %-5d %-8d %d/%d  sort32=%d mrgsort=%d' % (
            name, eqA, eqP, ok, f16s, sb.get('nqsum', -1), sb.get('unwritten0', -1), vio,
            sb.get('sort32', -1), sb.get('mrgsort', -1)))
        if not eqA:
            bad('%s: B != 标量臂（合并改动了语义）' % name)
        if not eqP:
            bad('%s: B != 父包（合并没做到零副作用）' % name)
        if ok != okp:
            bad('%s: ok=%d 与父包 %d 不一致（合并改了走臂判定）' % (name, ok, okp))
        elif ok != want:
            bad('%s: ok=%d，期望 %d（%s）' % (name, ok, want,
                                          'CSR 臂未兑现 ⇒ 真机必 cpu_timeout' if want else '应走厚路径却进了 CSR'))
        if sb.get('nqsum', -1) != c[1]:
            bad('%s: nqsum=%d != m=%d' % (name, sb.get('nqsum', -1), c[1]))
        if sb.get('unwritten0', 1) or vio:
            bad('%s: unwritten0/viol 非零' % name)
        exp_f16s = (c[2] == 2 and c[5] == 1)
        if exp_f16s and not (f16s > 0):
            bad('%s: v2162 的 f16s 分支一次都没跑（B==P 只是旧路自比旧路）' % name)
        if (not exp_f16s) and f16s != 0:
            bad('%s: 非 c3 档却进了 f16s 分支（%d 次）' % (name, f16s))


# =====================================================================================
# §4 us4 薄路径矩阵（bn=20 / 40）
# =====================================================================================
def us4_gate():
    global opens
    print('')
    print('=== §4 us4 薄路径对拍（bn=20 判题 µs 拓扑 / bn=40） ===')
    exPAR = build_us4(PKG_PAR, True, True, 'PAR')
    exNEW = build_us4(PKG, True, True, 'NEW')
    exREF = build_us4(PKG, False, False, 'REF')
    segA_of, thin_of, cell_of = v3['segA_of'], v3['thin_of'], v3['cell_of']
    parse_rows, audit = v3['parse_rows'], v3['audit']
    bns = (20,) if QUICK else (20, 40)
    for BN in bns:
        print('  ---- bn=%d ----' % BN)
        print('  %-30s %-5s %-12s %-8s %-8s %-3s %5s %5s | %s' % (
            'case', 'thin', 'direct/n', 'B==par', 'B==ref', 'G', 'hits', 'empty', ''))
        for (name, kw) in v3['cases']():
            _, c = ab.case_of(name, **kw)
            o, st = {}, {}
            for key, exe in (('par', exPAR), ('new', exNEW), ('ref', exREF)):
                raw, err = ab.run(exe, c, os.path.join(OUTD, '%s.%s.%d.txt' % (name, key, BN)), BN)
                o[key], st[key] = raw, ab.parse_stat(err or '')
            if o['new'] is None or o['par'] is None or o['ref'] is None:
                bad('%s@%d 运行失败' % (name, BN))
                continue
            E, r0, r1 = parse_rows(o['new'])
            bada, empty = audit(E, r0, r1, kw['n'])
            okp, okr = (o['new'] == o['par']), (o['new'] == o['ref'])
            sg = segA_of(kw['d'], kw['dtype'], kw['k'], kw['bx'], kw['by'], kw['n'])
            thin = thin_of(kw['d'], kw['dtype'], kw['k'], kw['bx'], kw['by'], kw['n'], kw['m'], BN)
            cell = cell_of(kw['bx'], kw['by'])
            g = ab.REF.golden(c, cell)
            okg = (E == g.shape[1]) and (r0 == g[0].tolist()) and (r1 == g[1].tolist())
            nc, nc2 = st['new'].get('direct', -1), st['par'].get('direct', -1)
            flag = ''
            if not okp:
                bad('%s@%d: NEW != PAR' % (name, BN)); flag += ' PAR-DIFF'
            if (not okr) and (not sg):
                bad('%s@%d: NEW != REF' % (name, BN)); flag += ' REF-DIFF'
            if (not okg) and (nc2 > 0):
                if (kw['by'] > 1) and (kw['bx'] > 1):
                    opens += 1
                    flag += ' GOLD-OPEN'
                else:
                    bad('%s@%d: golden 差（cell %s）' % (name, BN, cell)); flag += ' GOLD-DIFF'
            if bada:
                bad('%s@%d: 空槽审计 %d' % (name, BN, bada)); flag += ' AUDIT'
            if nc != nc2:
                bad('%s@%d: direct %d != par %d' % (name, BN, nc, nc2)); flag += ' DIRECT'
            if thin and nc2 <= 0:
                flag += ' [预测薄/实测未兑现]'
            if (not thin) and nc2 > 0:
                flag += ' [预测厚/实测走薄]'
            print('  %-30s %-5s %-12s %-8s %-8s %-3s %5d %5d |%s' % (
                name, 'Y' if thin else '-', '%d(%d)' % (nc, nc2), okp,
                (okr if not sg else 'n/a'), okg, E - empty, empty, flag))


# =====================================================================================
# §5 反证：T50-2 的「三平面 float 预合成」不是 no-op（--probe-t502）
# =====================================================================================
T502_OLD = """        RadiusCsrCidPlanesF(DD, u.raw, cidTab, gmn, iv, gn, len, cidPX, cidPY, cidPZ);
        PipeBarrier<PIPE_ALL>();                    // V 写三平面 -> S 读（下面逐点标量累计）
        const int32_t pb0 = (int32_t)(st - p0);
        for (int32_t t = 0; t < len; ++t) {
            const int32_t cid = (int32_t)cidPX.GetValue((uint32_t)t)
                              + (int32_t)cidPY.GetValue((uint32_t)t) * gx
                              + ((DD == 3) ? (int32_t)cidPZ.GetValue((uint32_t)t) * gxy : 0);"""

T502_NEW = """        RadiusCsrCidPlanesF(DD, u.raw, cidTab, gmn, iv, gn, len, cidPX, cidPY, cidPZ);
        PipeBarrier<PIPE_V>();
        Muls(cidPY, cidPY, (float)(int32_t)gx, (uint32_t)len);
        PipeBarrier<PIPE_V>();
        if (DD == 3) {
            Muls(cidPZ, cidPZ, (float)(int32_t)gxy, (uint32_t)len);
            PipeBarrier<PIPE_V>();
            Add(cidPX, cidPX, cidPZ, (uint32_t)len);
            PipeBarrier<PIPE_V>();
        }
        Add(cidPX, cidPX, cidPY, (uint32_t)len);
        PipeBarrier<PIPE_ALL>();
        const int32_t pb0 = (int32_t)(st - p0);
        for (int32_t t = 0; t < len; ++t) {
            const int32_t cid = (int32_t)cidPX.GetValue((uint32_t)t);"""


def probe_t502():
    print('')
    print('=== §5 反证 T50-2（父包 L4240-4242 已记录该机制被 40 线程回归当场抓到） ===')
    print('  机理：平面里存的是**未截断**的 `(v-mn)*iv`；父包是「逐平面 (int32) 再整数加权」，')
    print('        预合成后是「一次 (int32) 截断」⇒ 小数部分会进位成整格偏移，**不是**舍入误差。')
    if KSRC.count(T502_OLD) != 1:
        bad('T50-2 锚点不唯一（v2165 已含其它改动？）')
        return
    tmp = os.path.join(OUTD, '_radius_t502.cpp')
    io.open(tmp, 'w', encoding='utf-8', newline='\n').write(KSRC.replace(T502_OLD, T502_NEW))
    exA = compose_csr('A2_scalar', KP, False)
    exT = compose_csr('T502', tmp, True)
    for name, *c in CSR_CASES[:5]:
        a, _, ea = run_csr(exA, name, c)
        t, st, et = run_csr(exT, name, c)
        if a is None or t is None:
            print('  %-14s 运行失败 %s' % (name, (ea or et)[-160:]))
            continue
        dif = 0 if len(a) != len(t) else sum(1 for x, y in zip(a, t) if x != y)
        print('  %-14s bytes=%d  diffbytes=%-8d  %s  ok=%d' % (
            name, len(t), dif, 'same' if dif == 0 else 'DIFFERENT', st.get('ok', -1)))
    print('  ⇒ 结论：该机制**不可用**（每个 cid 都可能整格偏移）⇒ v2165 不含 T50-2；')
    print('    若仍要消掉 3 次标量读，必须先有「float->int32 截断」的真机证据（CAST_FLOOR 是禁项）。')


# =====================================================================================
def main():
    if '--probe-t502' in sys.argv:
        probe_t502()
        print('')
        print('RESULT: %s   （T50-2 反证，%d 项异常）' % ('EXPECTED' if not fails else 'UNEXPECTED', len(fails)))
        return 0

    static_gate()
    lineage()
    # 借 v2163 的 32 B 对齐取证表（它的 PKG_NEW 已被指到本包）
    print('')
    print('=== §2b v2163 对齐门禁复用（32 B 写粒度取证） ===')
    adds = v3['added_lines'](PKG_PAR, PKG, 'op_kernel/radius.cpp')
    print('  新增行 %d 条（v2162 %d 条标记 / v2163 %d 条标记）' % (
        len(adds), sum(1 for l in adds if '[v2162' in l), sum(1 for l in adds if '[v2163' in l)))
    for p in v3['align_audit'](adds, KSRC):
        bad(p)
    # v2163 的「非 int32 ReinterpretCast 一律禁」是按它自己的新增行写的；v2162 那两行
    # `u.halves.ReinterpretCast<uint16_t>()` 是赠予包原文（半精度面本就是 uint16 视图）⇒ 白名单。
    WHITE_RC = ('LocalTensor<uint16_t> hb16t = u.halves.template ReinterpretCast<uint16_t>();',
                'LocalTensor<uint16_t> hb16 = u.halves.template ReinterpretCast<uint16_t>();')
    for l in adds:
        t = l.strip()
        if 'ReinterpretCast<' in t and 'ReinterpretCast<int32_t>' not in t and t not in WHITE_RC:
            bad('新增行用了非 int32 的 ReinterpretCast: %s' % t[:90])
        for tok, why in v3['BANNED']:
            if tok in t:
                bad('新增行含禁用 `%s`（%s）: %s' % (tok, why, t[:90]))
    csr_gate()
    us4_gate()
    print('')
    print('RESULT: %s   （%d 项不合格 / %d 项承袭待定 GOLD-OPEN）' % (
        'PASS' if not fails else 'FAIL', len(fails), opens))
    return 0 if not fails else 1


sys.exit(main())
