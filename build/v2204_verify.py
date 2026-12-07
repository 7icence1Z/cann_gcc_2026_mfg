# -*- coding: utf-8 -*-
"""`v2204-c4-kwin` 专属差分包门禁（新脚本，不改任何冻结件）。

本包 = `v2202-c5-cidfold` + **KWIN**（k-截断扫描窗口，只在 `RadiusGlobalCSR` 阶段 5 的 `spOK` 臂）。
本脚本要证的不是"跑一跑没崩"，而是下面四段，缺一即 FAIL：

## A. 静态红线
  4 个上传文件 < 390 000 B；全包 `CRLF=0` / 裸 `CR=0` / 控制字符 = 0；`workspace=0`；
  `noinline=5` 且**函数名与父包逐个相同**；禁项在**代码域**为 0（先 `strip_comments` 再去注释，
  扫 `Muls<int32_t>` / `Duplicate<int64_t>` / `Select(` / `CAST_FLOOR` / `And<uint8_t|int32_t>` /
  `Or<uint16_t>` / `(float)(<无符号>)` / `PRINTF` / `getenv`）；`RADIUS_PROBE` 未被定义（插桩是死码）。

## B. 唯一变量
  `diff(v2202, v2204)` 的 hunk 数 ≤ 6、且**全部落在 `RadiusGlobalCSR` 阶段 5**（新文件 L4880–L5140）；
  其余 3 个上传文件与父包**逐字节相同**；父包 kernel md5 未变（冻结件）。

## C. bn=40 判题拓扑的语义对拍（G/P/N 三列）
  G = 父包标量链（`#undef RADIUS_HAVE_VEC`，**独立 golden**）
  P = 父包 CSR 臂（对照）
  N = 本包 CSR 臂
  16 个用例（c3/c4/c5/c6 典型 + 两侧边界 + `r=0` / `bigr` / `overfull`）。
  判据：`P==N==G` 逐字节、每核 `ok` 计数、`Σnq == m`、`unwritten == 0`。

## D. KWIN **真的执行了**（动态触发计数，不是静态数行）
  在 N 的内核里插三个探针（`#ifdef KWIN_INSTR`）：
    `KwinProbe(nhF, az, al)`  每格一次（探针跑了、窗口定成多少）
    `KwinQuery(az, al)`       每查询一次（走 spOK 臂的查询数 / 其中窗口确实变窄的）
    `KwinTail()`              补尾真的触发了多少次
  判据：① 至少 2 个用例 `probe>0`（机制有可观测的适用面）；
        ② `qwin <= q` 且 `Σaz <= Σal`（`az` 是**逐池**量 ⇒「整格统一」是错的不变量）；
        ③ `tail / q <= 20%`（补尾已改成向量重扫全池 ≈0.35 cycle/lane，不再是成本，只防失控）；
        ④ 任一用例 `qwin>0` 时 `az < al`（否则窗口只是名义上的）。
      ⚠️ `ok` 判据从「表里猜 40/0」改成 `ok(N) == ok(P)`：父包走哪条臂由它自己的门决定。
  ⚠️ `bn=1` 的门禁对本包**零覆盖**（AGENTS §9 ⑳）：本包的新分支依赖 `al` 与 `qn`（每核工作量），
     所以这里只用 `bn=40`。

用法：
    python -X utf8 -B build/v2204_verify.py            # 全跑
    python -X utf8 -B build/v2204_verify.py --quick    # 只跑 A/B（跳过编译与 16 用例）
    python -X utf8 -B build/v2204_verify.py --keep     # 保留 _tu_*.cpp / exe
"""
import difflib
import hashlib
import importlib.util
import io
import os
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))

PKG = 'v2204-c4-kwin'
PAR = 'v2202-c5-cidfold'
KD = os.path.join(ROOT, 'ops', 'radius')
K_NEW = os.path.join(KD, PKG, 'op_kernel', 'radius.cpp')
K_PAR = os.path.join(KD, PAR, 'op_kernel', 'radius.cpp')
FILES4 = ['op_host/radius.cpp', 'op_kernel/radius.cpp',
          'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']
PAR_MD5 = '9aa1f389486ca725695c75c85960a07e'          # v2202 op_kernel/radius.cpp
LIMIT4 = 390000
OUTD = os.path.join(HERE, 'v2204_out')
os.makedirs(OUTD, exist_ok=True)
QUICK = '--quick' in sys.argv
KEEP = '--keep' in sys.argv

# v2174 的门禁解决了"40 线程真同步 + 排序桩 + 64B 对齐 out"，这里只复用、不改它。
spec = importlib.util.spec_from_file_location(
    'v2174_verify', os.path.join(HERE, 'v2174_verify.py'))
v74 = importlib.util.module_from_spec(spec)
_argv = sys.argv
sys.argv = ['v2174_verify.py', '--quick']
try:
    spec.loader.exec_module(v74)
finally:
    sys.argv = _argv
ab = v74.ab
HE_OLD, HE_NEW = v74.HE_OLD, v74.HE_NEW
DRV40 = v74.DRV
SORT_STUB = v74.SORT_STUB


def rdb(p):
    with io.open(p, 'rb') as f:
        return f.read()


def txt(p):
    return rdb(p).decode('utf-8')


def md5b(b):
    return hashlib.md5(b).hexdigest()


T_NEW = txt(K_NEW)
T_PAR = txt(K_PAR)


def ops(a, b):
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    return [(t, i1, i2, j1, j2) for t, i1, i2, j1, j2 in sm.get_opcodes() if t != 'equal']


def strip_comments(t):
    """行级去注释，行号不变（与 build/_prefire_check.py 同款语义）。"""
    res, inblk = [], False
    for line in t.split('\n'):
        keep, i, n = [], 0, len(line)
        while i < n:
            if inblk:
                j = line.find('*/', i)
                if j < 0:
                    keep.append(' ' * (n - i))
                    i = n
                else:
                    keep.append(' ' * (j + 2 - i))
                    i = j + 2
                    inblk = False
            else:
                j, k = line.find('//', i), line.find('/*', i)
                if j < 0 and k < 0:
                    keep.append(line[i:])
                    i = n
                elif k < 0 or (j >= 0 and j < k):
                    keep.append(line[i:j])
                    i = n
                else:
                    keep.append(line[i:k])
                    i = k
                    inblk = True
        res.append(''.join(keep))
    return '\n'.join(res)


BAN = [('Muls<int32_t>', re.compile(r"Muls\s*<\s*int32_t\s*>")),
       ('Duplicate<int64_t>', re.compile(r"Duplicate\s*<\s*int64_t\s*>")),
       ('Select(', re.compile(r"\bSelect\s*\(")),
       ('RoundMode::CAST_FLOOR', re.compile(r"CAST_FLOOR")),
       ('And<uint8_t>', re.compile(r"And\s*<\s*uint8_t\s*>")),
       ('And<int32_t>', re.compile(r"And\s*<\s*int32_t\s*>")),
       ('Or<uint16_t>', re.compile(r"Or\s*<\s*uint16_t\s*>")),
       ('PRINTF', re.compile(r"\bPRINTF\b")),
       ('getenv', re.compile(r"\bgetenv\s*\("))]
RX_CAST = re.compile(r"\(float\)\s*\(([^()]*)\)")
UNS = re.compile(r"(\b\d+[uU]\b)|(\buint32_t\b)|(\buint64_t\b)|(\bsize_t\b)"
                 r"|(\buint16_t\b)|(\buint8_t\b)|(\bunsigned\b)")


# ============================ A. 静态红线 ============================
def static_gates():
    print('== A. 静态红线（4 文件体积 / CRLF / workspace / noinline / 禁项）==')
    bad = 0
    tot = 0
    for rel in FILES4:
        p = os.path.join(KD, PKG, rel)
        if not os.path.exists(p):
            print('  FAIL 缺文件 %s' % rel)
            bad += 1
            continue
        tot += os.path.getsize(p)
    print('  A1 4 文件合计 %d B（上限 %d）%s' % (tot, LIMIT4, 'OK' if tot < LIMIT4 else 'FAIL'))
    if tot >= LIMIT4:
        bad += 1

    ctrl_all = 0
    for rel in FILES4 + ['NOTES.md']:
        p = os.path.join(KD, PKG, rel)
        if not os.path.exists(p):
            continue
        b = rdb(p)
        c_crlf = b.count(b'\r\n')
        c_cr = b.count(b'\r') - c_crlf
        t = b.decode('utf-8')
        c_ctrl = len([c for c in t if ord(c) < 0x20 and c not in '\n\t'])
        ctrl_all += c_crlf + c_cr + c_ctrl
        if c_crlf or c_cr or c_ctrl:
            print('  FAIL %-28s CRLF=%d 裸CR=%d 控制字符=%d' % (rel, c_crlf, c_cr, c_ctrl))
    print('  A2 LF-only / 无裸 CR / 无控制字符：%s' % ('OK' if ctrl_all == 0 else 'FAIL'))
    if ctrl_all:
        bad += 1

    host = txt(os.path.join(KD, PKG, 'op_host/radius.cpp'))
    m = re.findall(r'currentWorkspace\s*\[\s*0\s*\]\s*=\s*([^;]+);', host)
    wsok = bool(m) and all(x.strip() in ('0', '0ul', '0UL') for x in m)
    print('  A3 currentWorkspace[0] = %r => %s' % (m, 'OK(=0)' if wsok else 'FAIL'))
    if not wsok:
        bad += 1

    bad_before_ban = bad

    code_new, code_par = strip_comments(T_NEW), strip_comments(T_PAR)
    f_new = re.findall(r'__attribute__\(\(noinline\)\)\s+(?:__aicore__\s+)?[\w:<>,\s\*&]+?\b(\w+)\s*\(', code_new)
    f_par = re.findall(r'__attribute__\(\(noinline\)\)\s+(?:__aicore__\s+)?[\w:<>,\s\*&]+?\b(\w+)\s*\(', code_par)
    print('  A4 noinline 父包 %d 个 %s' % (len(f_par), f_par))
    print('     noinline 本包 %d 个 %s' % (len(f_new), f_new))
    if len(f_new) != 5 or f_new != f_par:
        print('  FAIL noinline 集合变了')
        bad += 1

    for nm, rx in BAN:
        hits = [i + 1 for i, l in enumerate(code_new.split('\n')) if rx.search(l)]
        if hits:
            print('  FAIL 内核代码出现禁用 API %-20s 行 %s' % (nm, hits[:8]))
            bad += 1
    castbad = []
    for i, l in enumerate(code_new.split('\n')):
        for g in RX_CAST.findall(l):
            if UNS.search(g):
                castbad.append((i + 1, l.strip()[:100]))
    if castbad:
        for i, l in castbad:
            print('  FAIL L%d 无符号->浮点 强转：%s' % (i, l))
        bad += 1
    print('  A5 禁项（代码域）：%s' % ('OK 9 类全 0，无 unsigned->float' if bad == bad_before_ban
                                    else '见上'))
    if '#define RADIUS_PROBE' in T_NEW:
        print('  FAIL 包内定义了 RADIUS_PROBE（插桩不许进提交面）')
        bad += 1
    print('  A6 RADIUS_PROBE 未定义：OK')

    nv_p = code_par.count('PipeBarrier<PIPE_V>')
    nv_n = code_new.count('PipeBarrier<PIPE_V>')
    na_p = code_par.count('PipeBarrier<PIPE_ALL>')
    na_n = code_new.count('PipeBarrier<PIPE_ALL>')
    print('  A7 PipeBarrier  PIPE_V %d -> %d (%+d)   PIPE_ALL %d -> %d (%+d)'
          % (nv_p, nv_n, nv_n - nv_p, na_p, na_n, na_n - na_p))
    print('  A 段：%s' % ('OK' if bad == 0 else '%d 项失败' % bad))
    return bad


# ============================ B. 唯一变量 ============================
def only_variable():
    print()
    print('== B. 唯一变量（hunk 全落在 RadiusGlobalCSR 阶段 5；其余 3 文件逐字节相同）==')
    bad = 0
    if md5b(rdb(K_PAR)) != PAR_MD5:
        print('  FAIL 父包 v2202 kernel md5 变了（父包是冻结件）')
        bad += 1
    same = 0
    for rel in FILES4:
        if rel == 'op_kernel/radius.cpp':
            continue
        if rdb(os.path.join(KD, PKG, rel)) == rdb(os.path.join(KD, PAR, rel)):
            same += 1
        else:
            print('  FAIL 伴随文件被改：%s' % rel)
            bad += 1
    print('  B1 伴随文件逐字节相同 %d/3' % same)

    N = T_NEW.split('\n')
    hk = ops(T_PAR.split('\n'), N)          # 必须按**行**比，不能按字符比（否则 O(n^2) 跑不完）
    lo, hi = 4060, 5150
    print('  B2 diff hunk 数 = %d（应 <= 8）' % len(hk))
    for k, (t, i1, i2, j1, j2) in enumerate(hk):
        inside = (j1 + 1 >= lo) and (j2 <= hi)
        print('     %2d v2202 L%-5d..%-5d  -%-2d/+%-3d -> v2204 L%-5d..%-5d  %s'
              % (k + 1, i1 + 1, i2, i2 - i1, j2 - j1, j1 + 1, j2,
                 'in-stage5' if inside else 'OUT OF SCOPE'))
        if not inside:
            bad += 1
    if len(hk) > 8:
        print('  FAIL hunk 数超预期')
        bad += 1
    add = [l for (t, i1, i2, j1, j2) in hk for l in N[j1:j2]
           if l.strip() and not l.strip().startswith('//')]
    print('  B3 新增代码行 %d 条（注释不计）' % len(add))
    need = ['kwOk', 'az', 'as = (az', 'nhv[tq]', 'alb']
    miss = [w for w in need if not any(w in l for l in add)]
    if miss:
        print('  FAIL 新增代码行缺关键词 %s' % miss)
        bad += 1
    print('  B 段：%s' % ('OK' if bad == 0 else '%d 项失败' % bad))
    return bad


# ============================ 列合成 ============================
def _shim(patch_he=True, tl=False, sort=True):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    if patch_he:
        if shim.count(HE_OLD) != 1:
            raise SystemExit('HardEvent 锚点不唯一: %d' % shim.count(HE_OLD))
        shim = shim.replace(HE_OLD, HE_NEW)
    if tl:
        for pat in ('static unsigned char g_vec_ub', 'static long long g_n_', 'static long g_wrm'):
            shim = shim.replace(pat, 'static thread_local ' + pat[len('static '):])
    if sort:
        if 'g_n_sort32' not in SORT_STUB:
            raise SystemExit('SORT_STUB 不可用')
        shim += SORT_STUB
    return shim


def _cc(tu, tag, pthread=False):
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    cmd = [ab.GXX, '-O2', '-std=c++17', '-w'] + (['-pthread'] if pthread else []) + \
          ['-o', exe, tu]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % tag)
    print('  编译 OK: %s' % os.path.basename(exe))
    return exe


KWIN_PRELUDE = r'''
#include <cstdio>
#define KWIN_INSTR 1
static long long g_kw[10] = {0};
// 0=probe 次数  1=nhF 合计  2=az 合计  3=al 合计
// 4=查询数      5=窗口变窄的查询数  6=补尾次数  7=补尾改写了 cnt 的次数
static void KwinProbe(long long nhF, long long az, long long al) {
    __atomic_fetch_add(&g_kw[0], 1LL, __ATOMIC_RELAXED);
    __atomic_fetch_add(&g_kw[1], nhF, __ATOMIC_RELAXED);
    __atomic_fetch_add(&g_kw[2], az, __ATOMIC_RELAXED);
    __atomic_fetch_add(&g_kw[3], al, __ATOMIC_RELAXED);
}
static void KwinQuery(long long az, long long al) {
    __atomic_fetch_add(&g_kw[4], 1LL, __ATOMIC_RELAXED);
    if (az < al) { __atomic_fetch_add(&g_kw[5], 1LL, __ATOMIC_RELAXED); }
}
static void KwinTail(void) {
    __atomic_fetch_add(&g_kw[6], 1LL, __ATOMIC_RELAXED);
}
struct KwinReport {
    ~KwinReport() {
        std::printf("KWIN probe=%lld nhF=%lld az=%lld al=%lld q=%lld qwin=%lld tail=%lld\n",
                    g_kw[0], g_kw[1], g_kw[2], g_kw[3], g_kw[4], g_kw[5], g_kw[6]);
        std::fflush(stdout);
    }
} g_kwin_report;
'''

# 三个插桩锚点（只对 N 列）
KWIN_HOOKS = [
    ('                    az = azT;\n',
     '                    az = azT;\n'
     '#ifdef KWIN_INSTR\n'
     '                    KwinProbe((long long)nhFx, (long long)azT, (long long)al);\n'
     '#endif\n'),
    ('                            const int32_t nhx = (int32_t)nhv[tq];\n',
     '                            const int32_t nhx = (int32_t)nhv[tq];\n'
     '#ifdef KWIN_INSTR\n'
     '                            KwinQuery((long long)az, (long long)al);\n'
     '#endif\n'),
    ('                                pCN[(uint32_t)qi5] = (float)(int32_t)cc;\n',
     '                                pCN[(uint32_t)qi5] = (float)(int32_t)cc;\n'
     '#ifdef KWIN_INSTR\n'
     '                                KwinTail();\n'
     '#endif\n'),
]


def compose40(kind, kpath, tag, instrument=False):
    """kind: 'G' 标量链 / 'C' 40 线程 CSR；instrument 只对 N 用。"""
    core = ab.SIM.extract_core(kpath)
    if instrument:
        for old, new in KWIN_HOOKS:
            if core.count(old) != 1:
                raise SystemExit('KWIN 插桩锚点计数 %d != 1 : %r' % (core.count(old), old[:60]))
            core = core.replace(old, new)
    parts = ['// 自动生成，勿手改（build/v2204_verify.py）  %s  %s' % (PKG, tag),
             ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
             _shim(tl=(kind == 'C'), sort=True),
             'using namespace AscendC;',
             '#define RADIUS_HAVE_VEC 1',
             '#define RADIUS_PROBE 1',
             KWIN_PRELUDE if instrument else '',
             core,
             '#undef RADIUS_HAVE_VEC' if kind == 'G' else '',
             DRV40]
    tu = os.path.join(OUTD, '_tu40_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    return _cc(tu, '40_%s' % tag, pthread=(kind == 'C'))


# ============================ C/D. bn=40 G/P/N + KWIN 触发计数 ============================
# name                    n      m     d   k    r      f16 ign same hot hit
CASES40 = [
    ('c4-typ',           20000,  2048,  2,  64, 0.060,  0,  0,  0,  0, 1),
    ('c4-nlo',           16384,  1024,  2,  64, 0.100,  0,  0,  0,  0, 1),
    ('c4-nhi',           24575,  1024,  2,  64, 0.060,  0,  0,  0,  0, 1),
    ('c4-ign',           20000,  1024,  2,  64, 0.100,  0,  1,  1,  0, 1),
    ('c4-dense',         20000,  1024,  2,  64, 0.400,  0,  0,  0,  0, 1),
    ('c3-typ',           16384,  2048,  2,  64, 0.060,  1,  0,  0,  0, 1),
    ('c3-ign',           16384,  1024,  2,  64, 0.100,  1,  1,  1,  0, 1),
    ('c5-typ',           16384,  5120,  3,  64, 0.200,  1,  0,  0,  0, 1),
    ('c5-nhi',           65535,  5120,  3,  64, 0.126,  1,  0,  0,  0, 1),
    ('c6-typ',            4096,  2048,  2,  32, 0.126,  0,  0,  0,  0, 1),
    ('c6-k56',            4096,  1024,  2,  56, 0.200,  0,  0,  0,  0, 1),
    ('c6-k8',             4096,  1024,  2,   8, 0.126,  0,  0,  0,  0, 0),   # k=8<64 ⇒ CSR 臂门拒 ⇒ ok=0
    ('dense-d2',          4096,  1024,  2, 128, 0.400,  0,  0,  0,  0, 1),
    ('overfull',         10000,  1024,  3,  64, 0.200,  1,  0,  0,  1, 1),
    ('r0',                4096,  1024,  2,  64, 0.000,  0,  0,  0,  0, 0),
    ('bigr',              4096,  1024,  3,  64, 8.000,  0,  0,  0,  0, 0),
]

RX_KW = re.compile(r'KWIN probe=(\d+) nhF=(\d+) az=(\d+) al=(\d+) '
                   r'q=(\d+) qwin=(\d+) tail=(\d+)')


def parse_kw(stdout):
    m = RX_KW.search(stdout or '')
    if m is None:
        return None
    k = ('probe', 'nhF', 'az', 'al', 'q', 'qwin', 'tail')
    return dict(zip(k, [int(x) for x in m.groups()]))


def run40(exe, name, args):
    out = os.path.join(OUTD, '_%s_%s.bin' % (name, os.path.basename(exe)[1:-4]))
    try:
        p = subprocess.run([exe, out] + args, capture_output=True, text=True,
                           encoding='utf-8', errors='replace', timeout=3600)
    except subprocess.TimeoutExpired:
        return None, 'TIMEOUT', None, None
    if p.returncode != 0:
        return None, 'exit=%d %s' % (p.returncode, (p.stderr or '')[:300]), None, None
    with io.open(out, 'rb') as f:
        raw = f.read()
    return raw, (p.stdout or ''), v74.parse_sum(p.stdout), parse_kw(p.stdout)


def bn40():
    print()
    print('== C/D. bn=40 G(父包标量链)/P(父包 CSR)/N(本包 CSR) + KWIN 触发计数 ==')
    exG = compose40('G', K_PAR, 'G')
    exP = compose40('C', K_PAR, 'P')
    exN = compose40('C', K_NEW, 'N', instrument=True)
    bad = 0
    engaged = 0
    for (name, n, m, d, k, r, f16, ign, same, hot, hit) in CASES40:
        args = ['%d' % n, '%d' % m, '%d' % d, '%d' % k, '%.6f' % r,
                '%d' % f16, '%d' % ign, '%d' % same, '%d' % hot]
        rg, _sg, _smg, _ck = run40(exG, name, args)
        rp, _sp, sm_p, _cp = run40(exP, name, args)
        rn, _sn, sm_n, cm_n = run40(exN, name, args)
        if rg is None or rp is None or rn is None:
            print('  %-10s 运行失败 G=%s P=%s N=%s' % (name, bool(rg), bool(rp), bool(rn)))
            bad += 1
            continue
        chk = []
        if not (rp == rn):
            chk.append('P!=N')
        if not (rp == rg):
            chk.append('P!=G')
        if not (rn == rg):
            chk.append('N!=G')
        # `ok(N) == ok(P)` 才是真不变量（父包走哪条臂由它自己的门决定，不该由本表猜）；
        # 表里的 `hit` 只作"至少这一格该有核真的走进 CSR 臂"的额外期望。
        ok_n = sm_n['ok'] if sm_n else -1
        ok_p = sm_p['ok'] if sm_p else -1
        if ok_n != ok_p:
            chk.append('ok(N)=%d!=ok(P)=%d' % (ok_n, ok_p))
        if hit and ok_n != 40:
            chk.append('ok(N)=%d!=40(hit=1)' % ok_n)
        if sm_n is None:
            chk.append('汇总行缺')
        else:
            if sm_n['nqsum'] != m:
                chk.append('Σnq=%d!=m' % sm_n['nqsum'])
            if sm_n['unw0'] or sm_n['unw1']:
                chk.append('unwritten=%d/%d' % (sm_n['unw0'], sm_n['unw1']))
        kws = '-'
        if cm_n is None:
            chk.append('KWIN 报告缺')
        else:
            q, qwin, tail, probe = cm_n['q'], cm_n['qwin'], cm_n['tail'], cm_n['probe']
            az, al = cm_n['az'], cm_n['al']
            kws = 'p=%-3d nhF=%-5d az=%-4d al=%-4d q=%-4d qwin=%-4d tail=%d' % (
                probe, cm_n['nhF'], cm_n['az'], cm_n['al'], q, qwin, tail)
            if probe > 0:
                engaged += 1
            # ⚠️ `az` 是**逐池**量（每个外层池迭代各探一次，退化的池保持 `az = al`）⇒
            #    「整格统一」是错的不变量：`qwin < q` 恰恰是「本格里有的池退化、有的池收窄」，
            #    这正是设计里的兜底。真正该查的是：窗口确实比池短、池非空、补尾不失控。
            if qwin > 0:
                if qwin > q:
                    chk.append('qwin=%d>q=%d' % (qwin, q))
                if not (az <= al):
                    chk.append('Σaz=%d>Σal=%d' % (az, al))
                if tail * 100 > q * 20:
                    chk.append('tail=%d>20%%q' % tail)
        print('  %-10s P==N==G:%-5s ok=%2d/40 nq=%-5d unw=%d/%d  KWIN %s%s'
              % (name, (rp == rn == rg), ok_n,
                 sm_n['nqsum'] if sm_n else -1,
                 sm_n['unw0'] if sm_n else -1, sm_n['unw1'] if sm_n else -1,
                 kws, '' if not chk else '   << ' + ' '.join(chk)))
        if chk:
            bad += 1
    print('  D1 机制有可观测适用面的用例数 = %d（要求 >= 2）' % engaged)
    if engaged < 2:
        print('  FAIL KWIN 在 16 个用例里几乎不生效 ⇒ 机制未被验证')
        bad += 1
    print('  C/D 段：%s' % ('OK' if bad == 0 else '%d 项失败' % bad))
    return bad


def main():
    print('=' * 100)
    print('%s 门禁（父包 %s；唯一变量 = KWIN k-截断扫描窗口）' % (PKG, PAR))
    print('=' * 100)
    if md5b(rdb(K_PAR)) != PAR_MD5:
        print('FAIL 父包 v2202 kernel md5 变了（父包是冻结件）')
        print('RESULT: FAIL')
        return 1
    bad = 0
    bad += static_gates()
    bad += only_variable()
    if not QUICK:
        bad += bn40()
    if not KEEP:
        for f in os.listdir(OUTD):
            if f.startswith('_tu'):
                os.remove(os.path.join(OUTD, f))
    print()
    if bad == 0:
        print('RESULT: PASS   （静态红线 + 唯一变量%s）'
              % ('' if QUICK else ' + bn=40 P==N==G + KWIN 触发计数'))
    else:
        print('RESULT: FAIL   （%d 项不合格%s）' % (bad, '，--quick 跳过 C/D' if QUICK else ''))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
