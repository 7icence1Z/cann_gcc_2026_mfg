# -*- coding: utf-8 -*-
"""`v2202-c5-cidfold` 专属差分包门禁（新脚本，不改任何冻结件）。

本包 = `v2192-ms-tail3del` + `v2174-add-i32-cid` 的「三平面 → 单平面整数格号」折叠，
逐字移植。本脚本要证的不是"跑一跑没崩"，而是下面六条，缺一即 FAIL：

## A. 移植保真（移植本身是本包唯一变量）
  A1 `diff(v2192, v2202)` **恰好 14 块**，且每块的 **new 行**与 `diff(v2136, v2174)` 对应块
     **逐行相同**；每块的 **old 行**与 `v2136` 逐行相同（⇒ v2192 没改过这些行 ⇒ 正交）。
  A2 `diff(v2174, v2202)` **恰好 6 块**，且每块 new 行 = `diff(v2136, v2192)` 对应块。
  A3 3 个伴随文件与 v2192 **逐字节相同**（唯一变量只在 `op_kernel/radius.cpp`）。

## B. 静态红线
  4 文件 < 390 000 B；全包 CRLF=0 / 裸 CR=0 / 控制字符=0；`workspace=0`；
  `noinline=5`；`PipeBarrier<PIPE_V>`=293、`PIPE_ALL`=131（父包 283/131 + 折叠 10 道）；
  **禁项在代码域为 0**（先按 `_prefire_check.py` 同款 `strip_comments` 去注释，再扫
  `Muls<int32_t>` / `Duplicate<int64_t>` / `Select(` / `CAST_FLOOR` / `And<uint8_t|int32_t>` /
  `Or<uint16_t>` / `(float)(<无符号>)` / `PRINTF` / `getenv`；注释里的引用单独计数，不判 FAIL）。

## C. 阶梯单测（复用 `v2174_verify.py` 的 UNIT_DRV，逐字）
  `RadiusCsrIntMulScalar` vs 标量乘、`RadiusCsrCidInt` vs `RadiusCsrCid`，
  `gx,gy ∈ [1,32]`（判题 `gn<=13` 的超集）× `len ∈ {512,37,8,1}` × 3 种点位模式；
  含两条牙齿（乘数 +1 必须可见）。

## D. 常设门 29 用例的等价复刻（`_suite_vec.py` 对本谱系不可用的补全）
  冻结 `build/research/2dtile/shim2dt.h` **没有** `Sort32` / `MrgSort` / `MrgSortSrcList`，
  也**没有** `HardEvent::MTE2_S` ⇒ `build/_suite_vec.py <任何 v2192 谱系包>` 的 B 列必然
  编译失败（`v2192` 实测同样失败，见其 NOTES §4.6）。本脚本把 `_suite_vec.py` 的 29 个
  CASES **原样读出**（`ast.literal_eval`，不复制、不改写），在内存里给 shim 补上排序桩与
  `MTE2_S` 后重跑 **A==B 29/29**。这是"同用例、同驱动、同判据"的复刻，不是放宽。

## E. 判题拓扑 bn=40 的语义对拍（G/P/N 三列）
  G = v2192 标量链（`#undef RADIUS_HAVE_VEC`，独立 golden）
  P = v2192 CSR 臂（对照）
  N = v2202 CSR 臂（本包）
  16 个用例 = c3/c4/c5/c6 典型 + 两侧边界（n 分箱端点、K 档、r=0、退化网格、单格超满）。
  判据：`P==N==G` 逐字节、每核 `ok` 计数、`Σnq == m`、`unwritten == 0`。

## F. 折叠路径**真的执行了**（动态触发计数，不是静态数行）
  在 N 的内核里给 `RadiusCsrCidInt` 入口插 `CidFoldHook(DD, len)`，用 `__atomic` 全局计数，
  静态对象析构时打印 `CIDFOLD dd2=调用/ lane dd3=调用/ lane all=...`。
  ⇒ `hit=1` 的格必须 `all >= 80`（每核 ≥2 次：阶段 2 点 + 查询），D=2 格 `dd3==0`、
  D=3 格 `dd3>0` 且 `dd2==0`。同时静态断言 `cidPX/PY/PZ` 与 `RadiusCsrCid(mn` 调用为 0。

用法：
    python -X utf8 -B build/v2202_verify.py            # 全跑
    python -X utf8 -B build/v2202_verify.py --quick    # 跳过 29 用例复刻
    python -X utf8 -B build/v2202_verify.py --keep     # 保留 _tu_*.cpp / exe
"""
import ast
import hashlib
import importlib.util
import io
import os
import re
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))

PKG = 'v2202-c5-cidfold'
PAR = 'v2192-ms-tail3del'
SRC = 'v2174-add-i32-cid'
BASE = 'v2136-c2-thin-unlock'
KD = os.path.join(ROOT, 'ops', 'radius')
K_NEW = os.path.join(KD, PKG, 'op_kernel', 'radius.cpp')
FILES4 = ['op_host/radius.cpp', 'op_kernel/radius.cpp',
          'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']
PAR_MD5 = {'op_host/radius.cpp': '3a9117f4cbec71b55c9dc38203abcd38',
           'op_kernel/radius.cpp': '5322c8ba22d5aabc3f5ebc92d5e326d6',
           'op_kernel/radius_tiling.h': '1036a15004028cf2b3069319c56a7618',
           'op_kernel/tiling_key_radius.h': 'afada4ae46bf3485043760dd0bd40bde'}
LIMIT4 = 390000
OUTD = os.path.join(HERE, 'v2202_out')
os.makedirs(OUTD, exist_ok=True)
QUICK = '--quick' in sys.argv
KEEP = '--keep' in sys.argv

# v2174 的门禁已经解决了"40 线程真同步 + 排序桩 + 64B 对齐 out + 阶梯单测"四件事，
# 这里**只复用、不改它**（读文件 + import，不写回）。
spec = importlib.util.spec_from_file_location('v2174_verify', os.path.join(HERE, 'v2174_verify.py'))
v74 = importlib.util.module_from_spec(spec)
_vargv = sys.argv
sys.argv = ['v2174_verify.py', '--quick']
try:
    spec.loader.exec_module(v74)
finally:
    sys.argv = _vargv
ab = v74.ab
HE_OLD, HE_NEW = v74.HE_OLD, v74.HE_NEW
DRV40 = v74.DRV
SORT_STUB = v74.SORT_STUB
UNIT_DRV = v74.UNIT_DRV


def rdb(p):
    with io.open(p, 'rb') as f:
        return f.read()


def txt(p):
    b = rdb(p)
    return b.decode('utf-8')


def md5b(b):
    return hashlib.md5(b).hexdigest()


T_NEW = txt(K_NEW)
T_PAR = txt(os.path.join(KD, PAR, 'op_kernel', 'radius.cpp'))
T_SRC = txt(os.path.join(KD, SRC, 'op_kernel', 'radius.cpp'))
T_BASE = txt(os.path.join(KD, BASE, 'op_kernel', 'radius.cpp'))


# ============================ 通用 ============================
def ops(a, b):
    import difflib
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
UNS = re.compile(r"(\b\d+[uU]\b)|(\buint32_t\b)|(\buint64_t\b)|(\bsize_t\b)|(\buint16_t\b)|(\buint8_t\b)")


# ============================ A. 移植保真 ============================
def port_fidelity():
    print('== A. 移植保真（14 块逐行 = v2136->v2174；6 块逐行 = v2136->v2192）==')
    bad = 0
    B, O, N, T = T_BASE.split('\n'), T_PAR.split('\n'), T_NEW.split('\n'), T_SRC.split('\n')
    h_bt, h_on = ops(B, T), ops(O, N)
    if len(h_bt) != 14 or len(h_on) != 14:
        print('  FAIL hunk 数：v2136->v2174=%d, v2192->v2202=%d（应 14/14）' % (len(h_bt), len(h_on)))
        bad += 1
    for k, ((t1, b1, b2, t1a, t1b), (t2, o1, o2, n1, n2)) in enumerate(zip(h_bt, h_on)):
        ok_new = (N[n1:n2] == T[t1a:t1b])
        ok_old = (O[o1:o2] == B[b1:b2])
        print('  %2d  base L%-5d..%-5d -%d/+%-3d -> v2202 L%-5d..%-5d  new=%-4s old=%-4s'
              % (k + 1, b1 + 1, b2, b2 - b1, n2 - n1, n1 + 1, n2,
                 'OK' if ok_new else 'DIFF', 'OK' if ok_old else 'DIFF'))
        if not ok_new:
            bad += 1
        if not ok_old:
            print('      FAIL 该块的旧行在 v2192 里被改过（不正交）')
            bad += 1
    h_bo, h_tn = ops(B, O), ops(T, N)
    if len(h_bo) != 6 or len(h_tn) != 6:
        print('  FAIL 反方向 hunk 数：v2136->v2192=%d, v2174->v2202=%d（应 6/6）'
              % (len(h_bo), len(h_tn)))
        bad += 1
    for k, ((t1, b1, b2, o1, o2), (t2, t1a, t1b, n1, n2)) in enumerate(zip(h_bo, h_tn)):
        if N[n1:n2] != O[o1:o2] or T[t1a:t1b] != B[b1:b2]:
            print('  FAIL v2192 块 %d 在 v2202 里变形' % (k + 1))
            bad += 1
    # 伴随文件
    for rel in FILES4:
        if rel == 'op_kernel/radius.cpp':
            continue
        b = rdb(os.path.join(KD, PKG, rel))
        if b != rdb(os.path.join(KD, PAR, rel)):
            print('  FAIL %s 与 v2192 不是逐字节相同' % rel)
            bad += 1
    print('  A 段：%s' % ('OK（14 块原样移植 + 6 块父包改动不变形 + 3 伴随文件逐字节同）'
                          if bad == 0 else '%d 项失败' % bad))
    return bad


# ============================ B. 静态红线 ============================
def static_gates():
    print()
    print('== B. 静态红线 ==')
    bad, tot = 0, 0
    for rel in FILES4:
        p = os.path.join(KD, PKG, rel)
        if not os.path.isfile(p):
            print('  FAIL 缺文件 %s' % rel)
            bad += 1
            continue
        b = rdb(p)
        tot += len(b)
        print('  %-32s %8d B  md5=%s' % (rel, len(b), md5b(b)))
    print('  4 文件合计 %d B / 上限 %d B（余 %d）' % (tot, LIMIT4, LIMIT4 - tot))
    if tot >= LIMIT4:
        print('  FAIL 4 文件超限')
        bad += 1
    if md5b(rdb(K_NEW)) != '9aa1f389486ca725695c75c85960a07e':
        print('  FAIL kernel md5 与生成时记录不一致（%s）' % md5b(rdb(K_NEW)))
        bad += 1
    for rel, want in PAR_MD5.items():
        if rel == 'op_kernel/radius.cpp':
            continue
        got = md5b(rdb(os.path.join(KD, PKG, rel)))
        if got != want:
            print('  FAIL %s md5=%s（父包 %s）' % (rel, got, want))
            bad += 1
    # 换行/字符（全包）
    for dirp, _dn, fns in os.walk(os.path.join(KD, PKG)):
        for f in fns:
            p = os.path.join(dirp, f)
            b = rdb(p)
            ncrlf = b.count(b'\r\n')
            ncr = b.count(b'\r') - ncrlf
            if ncrlf or ncr:
                print('  FAIL %s CRLF=%d 裸CR=%d' % (os.path.relpath(p, KD), ncrlf, ncr))
                bad += 1
    raw = rdb(K_NEW)
    ctrl = [c for c in T_NEW if ord(c) < 0x20 and c not in '\n\t']
    print('  kernel: %d B, %d 行, CRLF=%d, 裸CR=%d, 控制字符=%d'
          % (len(raw), T_NEW.count('\n'), raw.count(b'\r\n'),
             raw.count(b'\r') - raw.count(b'\r\n'), len(ctrl)))
    if ctrl:
        bad += 1
    # workspace
    host = txt(os.path.join(KD, PKG, 'op_host', 'radius.cpp'))
    nws = host.count('currentWorkspace[0] = 0;')
    print('  workspace：`currentWorkspace[0] = 0;` × %d' % nws)
    if nws != 1:
        print('  FAIL workspace 不是严格 0')
        bad += 1
    # 结构计数
    code = strip_comments(T_NEW)
    ncount = len(re.findall(r'\bnoinline\b', T_NEW))
    npv = T_NEW.count('PipeBarrier<PIPE_V>')
    npa = T_NEW.count('PipeBarrier<PIPE_ALL>')
    print('  noinline=%d（应 5）  PipeBarrier<PIPE_V>=%d（应 293）  PIPE_ALL=%d（应 131）'
          % (ncount, npv, npa))
    for tag, got, want in (('noinline', ncount, 5), ('PIPE_V', npv, 293), ('PIPE_ALL', npa, 131)):
        if got != want:
            print('  FAIL %s=%d（应 %d）' % (tag, got, want))
            bad += 1
    # 折叠在场 / 旧路径退场
    must = ['static constexpr int cidIOff', 'RadiusCsrIntMulScalar', 'RadiusCsrCidInt',
            'constexpr RoundMode cidRM', 'RoundMode::CAST_TRUNC', 'u.cidA.GetValue',
            'cidIOff + 5 * pblk * 4',
            'RadiusCsrUB<2>::cidIOff == RadiusCsrUB<2>::oPZ',
            'v2174 DD==2 cid int planes must stay inside [oPZ, oPJ)',
            'v2174 DD==3 csr UB end']
    for k in must:
        if k not in T_NEW:
            print('  FAIL 缺本包机制标记：%s' % k)
            bad += 1
    gone = ['cidPX', 'cidPY', 'cidPZ']
    for k in gone:
        c = code.count(k)
        if c:
            print('  FAIL 旧三平面句柄 `%s` 在代码域出现 %d 次' % (k, c))
            bad += 1
    for k, want in (('RadiusCsrCidInt<DD>(', 4), ('RadiusCsrIntMulScalar(', 4),
                    ('RadiusCsrCid(mn', 0), ('cidA', 6), ('u.cidA.GetValue', 4)):
        got = code.count(k)
        print('  代码域 `%s` × %d（应 %d）' % (k, got, want))
        if got != want:
            print('  FAIL `%s` 计数不对' % k)
            bad += 1
    # 禁项：代码域 = 0；注释域只报数
    import difflib
    addl = [l for l in difflib.unified_diff(T_PAR.split('\n'), T_NEW.split('\n'), lineterm='', n=0)
            if l.startswith('+') and not l.startswith('+++')]
    add_code = strip_comments('\n'.join(addl))
    hits_code, hits_cmt = [], []
    for dom, name in ((code, 'whole'), (add_code, 'added')):
        for nm, rx in BAN:
            for m in rx.finditer(dom):
                ln = dom.count('\n', 0, m.start()) + 1
                hits_code.append('%s:%s:%d' % (name, nm, ln))
        for m in RX_CAST.finditer(dom):
            if UNS.search(m.group(1)):
                ln = dom.count('\n', 0, m.start()) + 1
                hits_code.append('%s:(float)(<unsigned>):%d' % (name, ln))
    for nm, rx in BAN:
        n0 = len(rx.findall(T_NEW))
        n1 = len(rx.findall(code))
        if n0 != n1:
            hits_cmt.append('%s: 注释里 %d 处、代码里 %d 处' % (nm, n0 - n1, n1))
    print('  禁项（代码域）：%s' % ('0' if not hits_code else '、'.join(hits_code[:8])))
    if hits_code:
        bad += 1
    if hits_cmt:
        print('  禁项（仅注释，按 v2174 原文保留，不判 FAIL）：%s' % '；'.join(hits_cmt))
    for pat in ('PRINTF', 'getenv'):
        if pat in code:
            print('  FAIL 内核代码出现禁用 API：%s' % pat)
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
    cmd = [ab.GXX, '-O2', '-std=c++17', '-w'] + (['-pthread'] if pthread else []) + ['-o', exe, tu]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % tag)
    print('  编译 OK: %s' % os.path.basename(exe))
    return exe


def compose29(kpath, vec, tag):
    """逐字复刻 build/_suite_vec.py 的 compose（只多补 shim 缺的排序桩 + MTE2_S）。"""
    drv = io.open(ab.DRV, encoding='utf-8').read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(kpath)
    parts = ['// 自动生成，勿手改（build/v2202_verify.py）  %s  29用例 %s' % (PKG, tag),
             ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, _shim(sort=True),
             'using namespace AscendC;',
             '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链',
             core, drv]
    tu = os.path.join(OUTD, '_tu29_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    return _cc(tu, '29_%s' % tag)


CID_ANCHOR = '    RadiusCsrCidPlanesF((int32_t)DD, src, idxt, mn, iv, gn, len, px, py, pz);'
CID_PRELUDE = r'''
#include <cstdio>
static long long g_cidf[8] = {0};
static void CidFoldHook(int dd, long long len) {
    __atomic_fetch_add(&g_cidf[4], 1LL, __ATOMIC_RELAXED);
    __atomic_fetch_add(&g_cidf[5], len, __ATOMIC_RELAXED);
    if (dd == 2) {
        __atomic_fetch_add(&g_cidf[0], 1LL, __ATOMIC_RELAXED);
        __atomic_fetch_add(&g_cidf[1], len, __ATOMIC_RELAXED);
    } else {
        __atomic_fetch_add(&g_cidf[2], 1LL, __ATOMIC_RELAXED);
        __atomic_fetch_add(&g_cidf[3], len, __ATOMIC_RELAXED);
    }
}
struct CidFoldReport {
    ~CidFoldReport() {
        std::printf("CIDFOLD dd2=%lld/%lld dd3=%lld/%lld all=%lld/%lld\n",
                    g_cidf[0], g_cidf[1], g_cidf[2], g_cidf[3], g_cidf[4], g_cidf[5]);
        std::fflush(stdout);
    }
} g_cidfold_report;
'''


def compose40(kind, kpath, tag, instrument=False):
    """kind: 'G' 标量链 / 'C' 40 线程 CSR；instrument 只对 N 用。"""
    core = ab.SIM.extract_core(kpath)
    if instrument:
        if core.count(CID_ANCHOR) != 1:
            raise SystemExit('CidFold 插桩锚点计数 %d != 1' % core.count(CID_ANCHOR))
        core = core.replace(CID_ANCHOR, '    CidFoldHook((int32_t)DD, (long long)len);\n' + CID_ANCHOR)
    parts = ['// 自动生成，勿手改（build/v2202_verify.py）  %s  %s' % (PKG, tag),
             ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
             _shim(tl=(kind == 'C'), sort=True),
             'using namespace AscendC;',
             '#define RADIUS_HAVE_VEC 1',
             '#define RADIUS_PROBE 1',
             CID_PRELUDE if instrument else '',
             core,
             '#undef RADIUS_HAVE_VEC' if kind == 'G' else '',
             DRV40]
    tu = os.path.join(OUTD, '_tu40_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    return _cc(tu, '40_%s' % tag, pthread=(kind == 'C'))


# ============================ C. 阶梯单测 ============================
def unit_test():
    print()
    print('== C. 阶梯单测（RadiusCsrIntMulScalar / RadiusCsrCidInt，gx,gy ∈ [1,32]）==')
    tu = os.path.join(OUTD, '_tu_unit.cpp')
    parts = ['// 自动生成（build/v2202_verify.py）',
             ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
             _shim(tl=False, sort=True), 'using namespace AscendC;',
             '#define RADIUS_HAVE_VEC 1', '#define RADIUS_PROBE 1',
             ab.SIM.extract_core(K_NEW), UNIT_DRV]
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = _cc(tu, 'unit')
    out = os.path.join(OUTD, 'unit.bin')
    p = subprocess.run([exe, out], capture_output=True, text=True,
                       encoding='utf-8', errors='replace', timeout=3600)
    print((p.stdout or '').rstrip())
    ok = (p.returncode == 0 and io.open(out, 'rb').read() == b'\x01')
    if not ok:
        sys.stderr.write((p.stderr or '')[:2000])
    print('  C 段：%s' % ('OK' if ok else 'FAIL'))
    return 0 if ok else 1


# ============================ D. 29 用例复刻 ============================
def suite29():
    print()
    print('== D. 常设门 29 用例复刻（A==B；shim 补排序桩 + MTE2_S）==')
    src = io.open(os.path.join(HERE, '_suite_vec.py'), encoding='utf-8', newline='').read()
    m = re.search(r'(?m)^CASES\s*=\s*(\[[\s\S]*?^\])', src)
    if m is None:
        raise SystemExit('在 build/_suite_vec.py 里找不到 CASES 字面量')
    cases = ast.literal_eval(m.group(1))
    assert len(cases) == 29, len(cases)
    print('  用例来源：build/_suite_vec.py L%d..L%d（原样读出 %d 条）'
          % (src.count('\n', 0, m.start()) + 1, src.count('\n', 0, m.end()) + 1, len(cases)))
    ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())
    exA = compose29(K_NEW, False, 'A')
    exB = compose29(K_NEW, True, 'B')
    bad = 0
    for (name, n, m, d, k, r, dt, ign, same, half) in cases:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                            same=same, half=half)
        oA = os.path.join(OUTD, '%s.%s.A.txt' % (PKG, name))
        oB = os.path.join(OUTD, '%s.%s.B.txt' % (PKG, name))
        rA, eA = ab.run(exA, c, oA, 1)
        rB, eB = ab.run(exB, c, oB, 1)
        if rA is None or rB is None:
            print('  %-24s 运行失败 A=%s B=%s' % (name, eA, eB))
            bad += 1
            continue
        same_bytes = (rA == rB)
        extra = '' if same_bytes else '  首个差异 @ %d' % next(
            (t for t in range(min(len(rA), len(rB))) if rA[t] != rB[t]), min(len(rA), len(rB)))
        print('  %-24s A==B: %-5s  %d B%s' % (name, same_bytes, len(rA), extra))
        if not same_bytes:
            bad += 1
    print('  D 段：%s（%d/%d 一致）' % ('OK' if bad == 0 else 'FAIL', len(cases) - bad, len(cases)))
    return bad


# ============================ E/F. bn=40 G/P/N + 触发计数 ============================
# name                    n      m     d   k    r      f16 ign same hot hit
CASES40 = [
    ('c4-typ',           20000,  2048,  2,  64, 0.060,  0,  0,  0,  0, 1),
    ('c4-nlo',           16384,  1024,  2,  64, 0.100,  0,  0,  0,  0, 1),
    ('c4-nhi',           24575,  1024,  2,  64, 0.060,  0,  0,  0,  0, 1),
    ('c3-typ',           16384,  2048,  2,  64, 0.060,  1,  0,  0,  0, 1),
    ('c3-ign',           16384,  1024,  2,  64, 0.100,  1,  1,  1,  0, 1),
    ('c5-typ',           16384,  5120,  3,  64, 0.200,  1,  0,  0,  0, 1),
    ('c5-nlo',           57344,  5120,  3,  64, 0.200,  1,  0,  0,  0, 1),
    ('c5-nhi',           65535,  5120,  3,  64, 0.126,  1,  0,  0,  0, 1),
    ('c6-typ',            4096,  2048,  2,  32, 0.126,  0,  0,  0,  0, 1),
    ('c6-n8191',          8191,  1024,  2,  32, 0.126,  0,  0,  0,  0, 1),
    ('c6-k56',            4096,  1024,  2,  56, 0.200,  0,  0,  0,  0, 1),
    ('dense-d2',          4096,  1024,  2, 128, 0.400,  0,  0,  0,  0, 1),
    ('dense-d3',          4096,  1024,  3,  64, 0.400,  1,  0,  0,  0, 1),
    ('overfull',         10000,  1024,  3,  64, 0.200,  1,  0,  0,  1, 1),
    ('r0',                4096,  1024,  2,  64, 0.000,  0,  0,  0,  0, 0),
    ('bigr',              4096,  1024,  3,  64, 8.000,  0,  0,  0,  0, 0),
]


def parse_cid(stdout):
    m = re.search(r'CIDFOLD dd2=(\d+)/(\d+) dd3=(\d+)/(\d+) all=(\d+)/(\d+)', stdout or '')
    if m is None:
        return None
    k = ('dd2c', 'dd2l', 'dd3c', 'dd3l', 'allc', 'alll')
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
    return raw, (p.stdout or ''), v74.parse_sum(p.stdout), parse_cid(p.stdout)


def bn40():
    print()
    print('== E/F. bn=40 G(v2192 标量)/P(v2192 CSR)/N(v2202 CSR) + 折叠触发计数 ==')
    k_par = os.path.join(KD, PAR, 'op_kernel', 'radius.cpp')
    exG = compose40('G', k_par, 'G')
    exP = compose40('C', k_par, 'P')
    exN = compose40('C', K_NEW, 'N', instrument=True)
    bad = 0
    for (name, n, m, d, k, r, f16, ign, same, hot, hit) in CASES40:
        args = ['%d' % n, '%d' % m, '%d' % d, '%d' % k, '%.6f' % r,
                '%d' % f16, '%d' % ign, '%d' % same, '%d' % hot]
        rg, so_g, _sg, _cg = run40(exG, name, args)
        rp, so_p, sm_p, _cp = run40(exP, name, args)
        rn, so_n, sm_n, cm_n = run40(exN, name, args)
        if rg is None or rp is None or rn is None:
            print('  %-12s 运行失败 G=%s P=%s N=%s' % (name, bool(rg), bool(rp), bool(rn)))
            bad += 1
            continue
        chk = []
        if not (rp == rn):
            chk.append('P!=N')
        if not (rp == rg):
            chk.append('P!=G')
        if not (rn == rg):
            chk.append('N!=G')
        want_ok = 40 if hit else 0
        ok_n = sm_n['ok'] if sm_n else -1
        if ok_n != want_ok:
            chk.append('ok(N)=%d!=%d' % (ok_n, want_ok))
        if sm_n is None:
            chk.append('汇总行缺')
        else:
            if sm_n['nqsum'] != m:
                chk.append('Σnq=%d!=m' % sm_n['nqsum'])
            if sm_n['unw0'] or sm_n['unw1']:
                chk.append('unwritten=%d/%d' % (sm_n['unw0'], sm_n['unw1']))
        if cm_n is None:
            chk.append('CIDFOLD 缺')
        elif hit:
            if cm_n['allc'] < 80:
                chk.append('折叠调用=%d<80' % cm_n['allc'])
            if cm_n['alll'] <= 0:
                chk.append('折叠 lane=0')
            # `lane` 恰好 = n + m ⇒ 每点/每查询的格号**只算了一次**（`cidCache` 命中，
            #   阶段 4 没有重算）。若哪天变成 2(n+m)，就是缓存失效、折叠被跑了两遍。
            if cm_n['alll'] != n + m:
                chk.append('lane=%d!=n+m=%d' % (cm_n['alll'], n + m))
            if d == 2 and cm_n['dd3c'] != 0:
                chk.append('D2 却走了 dd3')
            if d == 3 and cm_n['dd2c'] != 0:
                chk.append('D3 却走了 dd2')
            if d == 3 and cm_n['dd3c'] == 0:
                chk.append('D3 的 dd3 一次没跑')
        cid = ('-  ' if cm_n is None else
               'dd2=%d dd3=%d all=%d lane=%d' % (cm_n['dd2c'], cm_n['dd3c'],
                                                 cm_n['allc'], cm_n['alll']))
        print('  %-12s P==N==G:%-5s ok=%2d/40 nq=%-4d unw=%d/%d  CIDFOLD %s%s'
              % (name, (rp == rn == rg), ok_n, sm_n['nqsum'] if sm_n else -1,
                 sm_n['unw0'] if sm_n else -1, sm_n['unw1'] if sm_n else -1,
                 cid, '' if not chk else '   << ' + ' '.join(chk)))
        if chk:
            bad += 1
    print('  E/F 段：%s' % ('OK' if bad == 0 else '%d 项失败' % bad))
    return bad


def main():
    print('=' * 100)
    print('%s 差分门禁（父包 %s；cidfold 源 %s）' % (PKG, PAR, SRC))
    print('=' * 100)
    if md5b(rdb(os.path.join(KD, PAR, 'op_kernel', 'radius.cpp'))) != PAR_MD5['op_kernel/radius.cpp']:
        print('FAIL 父包 v2192 kernel md5 变了（父包是冻结件）')
        print('RESULT: FAIL')
        return 1
    bad = 0
    bad += port_fidelity()
    bad += static_gates()
    bad += unit_test()
    if not QUICK:
        bad += suite29()
    bad += bn40()
    if not KEEP:
        for f in os.listdir(OUTD):
            if f.startswith('_tu'):
                os.remove(os.path.join(OUTD, f))
    print()
    if bad == 0:
        print('RESULT: PASS   (14 块原样移植 + 静态红线 + 阶梯单测 + 29 用例 A==B + bn=40 P==N==G + 折叠触发计数)')
    else:
        print('RESULT: FAIL   (%d 项不合格)' % bad)
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
