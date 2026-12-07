# -*- coding: utf-8 -*-
# =============================================================================
# v2203-c6-csr-fix 的本机门禁（**只证语义与结构，不证时间**；本机无 NPU / 无 CANN）
#
#   唯一变量：`kW`（k % 8 != 0）档的「准入 + 布局」一起钉回 c4/c5 真机验证过的那一套
#     · 准入：k 窗 [9,31] -> [3,63]（m/n/kW 判据逐字保留）
#     · 布局：kW 只允许 (Gs=32, C=1024, hInO1=false, qInO0=4, stg=false, kScal=true)
#             其余一律 40 核一致 `return false`（= 父包在这些形状上本来就在做的事）
#
#   件：
#     A 静态红线：4 文件体积/CRLF/控制字符、tiling 头逐字节继承、禁用构造、noinline=5、
#                 workspace[0]=0、6 个补丁记号在位、**host/kernel 准入同形**（穷举网格）
#     B 布局解析式：穷举 kW 形状 ⇒ 只可能得到 1 种配置（== c4 的），绝不落到新档上
#     C bn=40（判题拓扑）三臂对拍：G(父包标量链) / P(父包 CSR) / N(本包 CSR)
#                 c1..c8 形状 10 例回归 + 20 例 c6 kW（hit / fail-closed / 父包进本包退）+ 1 例都不进
#
#   用法：python -X utf8 -B build/v2203_verify.py [--keep] [--suite]
# =============================================================================
import hashlib
import importlib.util
import io
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
KD = os.path.join(ROOT, 'ops', 'radius')

PKG = 'v2203-c6-csr-fix'
PAR = 'v2202-c5-cidfold'
K_NEW = os.path.join(KD, PKG, 'op_kernel', 'radius.cpp')
H_NEW = os.path.join(KD, PKG, 'op_host', 'radius.cpp')
FILES4 = ['op_host/radius.cpp', 'op_kernel/radius.cpp',
          'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']
PAR_MD5 = {'op_host/radius.cpp': '3a9117f4cbec71b55c9dc38203abcd38',
           'op_kernel/radius.cpp': '9aa1f389486ca725695c75c85960a07e',
           'op_kernel/radius_tiling.h': '1036a15004028cf2b3069319c56a7618',
           'op_kernel/tiling_key_radius.h': 'afada4ae46bf3485043760dd0bd40bde'}
LIMIT4 = 390000
KEEP = '--keep' in sys.argv
WANT_SUITE = '--suite' in sys.argv

# ------------------------------------------------------------------ 复用仪器 --
#   直接 import v2202_verify（它自己再 import v2174_verify 拿 40 线程驱动 / shim / 排序桩），
#   把它的 PKG / OUTD / K_NEW 换成我们的，**不改它一个字节**。
spec = importlib.util.spec_from_file_location('v2202_verify', os.path.join(HERE, 'v2202_verify.py'))
v22 = importlib.util.module_from_spec(spec)
_argv = sys.argv
sys.argv = ['v2202_verify.py', '--quick']
try:
    spec.loader.exec_module(v22)
finally:
    sys.argv = _argv
ab = v22.ab
OUTD = os.path.join(HERE, 'v2203_out')
os.makedirs(OUTD, exist_ok=True)
v22.PKG = PKG
v22.OUTD = OUTD
v22.K_NEW = K_NEW

spec2 = importlib.util.spec_from_file_location('v2203_model', os.path.join(HERE, 'v2203_c6_fix', 'layout_model.py'))
mdl = importlib.util.module_from_spec(spec2)
spec2.loader.exec_module(mdl)


def rdb(p):
    with io.open(p, 'rb') as f:
        return f.read()


def txt(p):
    return rdb(p).decode('utf-8')


def md5b(b):
    return hashlib.md5(b).hexdigest()


T_NEW = txt(K_NEW)
T_H_NEW = txt(H_NEW)
STRIP = v22.strip_comments(T_NEW)
STRIP_H = v22.strip_comments(T_H_NEW)

# ============================ A. 静态红线 ============================
BANNED = ['And<uint8_t>', 'And<int32_t>', 'Or<uint16_t>', 'Muls<int32_t>',
          'Duplicate<int64_t>', 'Select(', 'RoundMode::CAST_FLOOR',
          'PRINTF', 'getenv']

MARKS = [
    'const bool kAny = ((DD == 2) && !FP16 && ((a.k & 7) != 0) &&',
    'if (a.m > 131072) { return false; }\n    if (!kAny) {',
    'const int32_t ciHi = kW ? 1 : 5;',
    'const int32_t hN = (f16s || kW) ? 1 : 2;',
    'const int32_t si0 = kW ? 1 : 0;',
    'const bool csr_frame = (SMALL_US == 0u) && (bx <= 1u) && (by <= 1u) &&',
    'kW_h ? ((k >= 3) && (k <= 63)) : ((k >= 9) && (k <= 31))',
]


def sec_static():
    print()
    print('== A. 静态红线 ==')
    bad = 0
    # A1 父包冻结（4 文件 md5）
    for rel, want in PAR_MD5.items():
        got = md5b(rdb(os.path.join(KD, PAR, rel)))
        if got != want:
            print('  FAIL 父包 %s md5 %s != %s' % (rel, got, want))
            bad += 1
    print('  A1 父包 %s 四文件 md5 未变（冻结件）: %s' % (PAR, 'OK' if bad == 0 else 'FAIL'))
    # A2 4 文件体积 / CRLF / 控制字符 / md5
    tot = 0
    for rel in FILES4:
        b = rdb(os.path.join(KD, PKG, rel))
        tot += len(b)
        t = b.decode('utf-8')
        crlf = b.count(b'\r\n')
        ctrl = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
        ok = (crlf == 0 and not ctrl)
        print('     %-30s %7d B  md5=%s  CRLF=%d  CTRL=%d  %s'
              % (rel, len(b), md5b(b), crlf, len(ctrl), 'OK' if ok else 'FAIL'))
        if not ok:
            bad += 1
    ok = tot < LIMIT4
    print('  A2 四文件合计 %d B < %d : %s（余 %d）' % (tot, LIMIT4, 'OK' if ok else 'FAIL', LIMIT4 - tot))
    if not ok:
        bad += 1
    # A3 两个 tiling 头逐字节继承父包（本包不该动它们）
    for rel in ('op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
        same = rdb(os.path.join(KD, PKG, rel)) == rdb(os.path.join(KD, PAR, rel))
        print('  A3 %s 与父包逐字节相同: %s' % (rel, 'OK' if same else 'FAIL'))
        if not same:
            bad += 1
    # A4 禁用构造（去注释后计数）
    for tok in BANNED:
        c = STRIP.count(tok)
        cs = STRIP_H.count(tok)
        if c or cs:
            print('  FAIL 禁用构造 %-22s kernel=%d host=%d' % (tok, c, cs))
            bad += 1
    print('  A4 9 个禁用构造（去注释后）全 0: %s' % ('OK' if bad == 0 else '见上'))
    # A5 AICore 禁 unsigned<->浮点
    for pat in (r'\(float\)\(uint', r'\(float\)\( *\('):
        if re.search(pat, STRIP):
            print('  FAIL 疑似 `(float)(<无符号>)` 强转: %s' % pat)
            bad += 1
    print('  A5 `(float)(uint...)` / `(float)((...` 计数 0')
    # A6 noinline = 5
    n = STRIP.count('noinline')
    print('  A6 noinline 计数 = %d（要求 5）: %s' % (n, 'OK' if n == 5 else 'FAIL'))
    if n != 5:
        bad += 1
    # A7 workspace = 0
    hw = STRIP_H.count('GetWorkspaceSizes(1)')
    z = STRIP_H.count('currentWorkspace[0] = 0;')
    print('  A7 GetWorkspaceSizes(1) 出现 %d 次、`currentWorkspace[0] = 0;` 出现 %d 次: %s'
          % (hw, z, 'OK' if (hw == z and z >= 1) else 'FAIL'))
    if not (hw == z and z >= 1):
        bad += 1
    # A8 补丁记号
    for mk in MARKS:
        c = (T_NEW + T_H_NEW).count(mk)
        if c != 1:
            print('  FAIL 补丁记号出现 %d 次: %s' % (c, mk[:60]))
            bad += 1
    print('  A8 7 个补丁记号各出现 1 次: %s' % ('OK' if bad == 0 else '见上'))
    # A9 host / kernel 准入同形（穷举）
    bad += gate_mirror()
    return bad


# ---- host / kernel 准入的 Python 镜像（两边各自逐字翻译，然后对网格）----
def k_admit_par(d, f16, k, n, m, seg, bn):
    """父包 v2202 kernel L4028-4061 的准入镜像（`kAny = false`）。"""
    if seg or bn != 40:
        return False
    kW = (k & 7) != 0
    if m < (1024 if kW else 512):
        return False
    if n > 8388608:
        return False
    d2 = (d == 2)
    if n < 4096:
        return False
    if m > 131072:
        return False
    if kW:
        if not (d2 and not f16 and 9 <= k <= 31 and 4096 <= n <= 8192):
            return False
    elif (16 if (d2 and f16) else 32) > k or k > 2048:
        return False
    if d == 3 and k > 1024:
        return False
    return True


def k_admit(d, f16, k, n, m, seg, bn):
    """kernel L4028-4069 的准入（本包；不含容量闸与 o0/o1 指针门）。"""
    if seg or bn != 40:
        return False
    kW = (k & 7) != 0
    if m < (1024 if kW else 512):
        return False
    if n > 8388608:
        return False
    d2 = (d == 2)
    kAny = (d2 and not f16 and kW and 3 <= k <= 63 and 4096 <= n <= 8192)
    if m > 131072:
        return False
    if not kAny:
        if n < 4096:
            return False
        if kW:
            if not (d2 and not f16 and 9 <= k <= 31 and 4096 <= n <= 8192):
                return False
        elif (16 if (d2 and f16) else 32) > k or k > 2048:
            return False
    if d == 3 and k > 1024:
        return False
    return True


def h_use_csr_par(d, f16, k, n, m, bx, by, aiv, r, sm):
    """父包 v2202 host L102-113 的逐字镜像（kW 支只有 k in [9,31]）。"""
    kW = (k & 7) != 0
    f16d2 = f16 and (d == 2)
    frame = (sm == 0) and (bx <= 1) and (by <= 1) and (d in (2, 3)) and (aiv == 40) and \
            (r > 0.0) and (r * r <= 3.402823466e38)
    return (frame and 4096 <= n <= 16777216 and
            (m >= (1024 if kW else 512)) and (m <= 131072) and
            ((((f16d2 and k >= 16) or (k >= 32)) and k <= 2048 and (k % 8 == 0)) or
             ((not f16) and (d == 2) and (n <= 8192) and (9 <= k <= 31))))


def h_use_csr(d, f16, k, n, m, bx, by, aiv, r, sm):
    """host `csr_shaped` 的逐字镜像（本包）。"""
    kW = (k & 7) != 0
    f16d2 = f16 and (d == 2)
    frame = (sm == 0) and (bx <= 1) and (by <= 1) and (d in (2, 3)) and (aiv == 40) and \
            (r > 0.0) and (r * r <= 3.402823466e38)
    return (frame and 4096 <= n <= 16777216 and
            (m >= (1024 if kW else 512)) and (m <= 131072) and
            ((((f16d2 and k >= 16) or (k >= 32)) and k <= 2048 and (k % 8 == 0)) or
             ((not f16) and (d == 2) and (n <= 8192) and
              ((3 <= k <= 63) if kW else (9 <= k <= 31)))))


def gate_mirror():
    """不变式：本包**不新增** host/kernel 准入分歧（父包已有一处，保持原样）。"""
    ks = list(range(1, 72)) + [128, 255, 256, 1024, 1025]
    ns = [1024, 4095, 4096, 4097, 8191, 8192, 8193, 16384, 20000, 65536]
    ms = [512, 1023, 1024, 4096, 12288, 131072, 131073]
    bad = 0
    n_cmp = 0
    mis_new, mis_par = set(), set()
    for d in (2, 3):
        for f16 in (False, True):
            for k in ks:
                for n in ns:
                    for m in ms:
                        key = (d, f16, k, n, m)
                        n_cmp += 1
                        if k_admit(d, f16, k, n, m, False, 40) != \
                                h_use_csr(d, f16, k, n, m, 1, 1, 40, 0.5, 0):
                            mis_new.add(key)
                        if k_admit_par(d, f16, k, n, m, False, 40) != \
                                h_use_csr_par(d, f16, k, n, m, 1, 1, 40, 0.5, 0):
                            mis_par.add(key)
    new_only = sorted(mis_new - mis_par)
    if new_only:
        for key in new_only[:8]:
            print('  FAIL 新增准入分歧 d=%d f16=%d k=%d n=%d m=%d' % key)
        bad += 1
    # 反向：seg / 核数 / SMALL_US / r 不合法时两边都必须 False
    extra = [(k_admit(2, 0, 7, 4096, 12288, True, 40), False),
             (k_admit(2, 0, 7, 4096, 12288, False, 20), False),
             (h_use_csr(2, 0, 7, 4096, 12288, 2, 1, 40, .5, 0), False),
             (h_use_csr(2, 0, 7, 4096, 12288, 1, 1, 20, .5, 0), False),
             (h_use_csr(2, 0, 7, 4096, 12288, 1, 1, 40, .5, 1), False),
             (h_use_csr(2, 0, 7, 4096, 12288, 1, 1, 40, 0.0, 0), False),
             (h_use_csr(2, 0, 7, 4096, 12288, 1, 1, 40, -1.0, 0), False)]
    for got, want in extra:
        if bool(got) != bool(want):
            print('  FAIL 边角准入 %s != %s' % (got, want))
            bad += 1
    print('  A9 准入门同形：%d 组网格，本包分歧 %d 处、父包分歧 %d 处、'
          '**新增** %d 处；7 条边角 ⇒ %s'
          % (n_cmp, len(mis_new), len(mis_par), len(new_only), 'OK' if bad == 0 else 'FAIL'))
    print('     （父包既有的那处分歧 = `!kW ∧ d=2 ∧ fp32 ∧ k∈[9,31] ∧ 8|k` 上 host 开 CSR、'
          'kernel 却 return false；40 核一致，不引发屏障错配，本包不动它）')
    return 1 if bad else 0


# ============================ B. 布局解析式 ============================
def sec_layout():
    print()
    print('== B. kW 布局的解析式（穷举 ⇒ 只可能 1 种配置）==')
    bad = 0
    seen = set()
    n_ok = 0
    for k in range(3, 64):
        if (k & 7) == 0:
            continue
        for m in list(range(1024, 20480, 1024)) + [24576, 32768, 49152, 65536, 100000, 131072]:
            for n in (4096, 4097, 6144, 8191):
                c = mdl.search(m, k, n, True)
                if c is None:
                    continue
                n_ok += 1
                seen.add((c['G'], c['C'], c['hInO1'], c['qInO0'], c['stg'], c['kScal'], c['shHist']))
    want = {(32, 1024, False, 4, False, True, 1)}
    pk = all(s[1] == 1024 and s[2] is False and s[3] == 4 and s[4] is False for s in seen)
    print('  可行 kW 形状 %d 个；实际配置集合 %d 种' % (n_ok, len(seen)))
    for s in sorted(seen):
        print('    G=%2d C=%4d hInO1=%-5s qInO0=%d stg=%-5s kScal=%-5s shHist=%d'
              % (s[0], s[1], s[2], s[3], s[4], s[5], s[6]))
    if not (len(seen) == 1 and pk and seen == want):
        print('  FAIL kW 落在了非 c4 配置上')
        bad += 1
    print('  B1 kW 唯一配置 == c4 的 (32,1024,false,4,false,true,shHist=1): %s'
          % ('OK' if bad == 0 else 'FAIL'))
    # 父包同一个网格上到底选了什么（只报统计）
    stat = {}
    for k in range(3, 64):
        if (k & 7) == 0:
            continue
        for m in list(range(1024, 20480, 2048)) + [24576, 32768, 49152, 65536, 131072]:
            for n in (4096, 6144, 8191):
                c = mdl.search(m, k, n, False)
                key = 'fail-closed' if c is None else (
                    'C=1024/H->o0/qs=4/kScal' if mdl.proven(c) else
                    ('stg' if c['stg'] else ('H->o1' if c['hInO1'] else 'C<%d' % c['C'])))
                stat[key] = stat.get(key, 0) + 1
    print('  B2 父包在同一个 kW 网格上的选择分布：')
    for kk, v in sorted(stat.items(), key=lambda t: -t[1]):
        print('    %-28s %d' % (kk, v))
    return bad


# ============================ C. bn=40 三臂对拍 ============================
# name, n, m, d, k, r, f16, ign, same, hot, kind
#   kind: reg  = 父包既有的形状（!kW）⇒ 必须 P==N==G 且 ok 与父包一致
#         hit  = c6 kW 且 C=1024 装得下 ⇒ 本包进 CSR：ok=40、输出 == G
#         fb   = c6 kW 且父包进 CSR（但落在**真机从未跑过**的配置上）、本包 fail-closed ⇒ ok=0
#         fc   = c6 kW 两边都 fail-closed ⇒ ok=0
CASES = [
    # ---- reg：c1..c8 的既有形状（与父包逐字节相同）----
    ('reg-c4-typ',   20000,  2048, 2, 64, 0.060, 0, 0, 0, 0, 'reg'),
    ('reg-c4-nlo',   16384,  1024, 2, 64, 0.100, 0, 0, 0, 0, 'reg'),
    ('reg-c4-nhi',   24575,  1024, 2, 64, 0.060, 0, 0, 0, 0, 'reg'),
    ('reg-c3-typ',   16384,  2048, 2, 64, 0.060, 1, 0, 0, 0, 'reg'),
    ('reg-c5-typ',   16384,  5120, 3, 64, 0.200, 1, 0, 0, 0, 'reg'),
    ('reg-c5-nhi',   65535,  5120, 3, 64, 0.126, 1, 0, 0, 0, 'reg'),
    ('reg-c6-k32',    4096,  2048, 2, 32, 0.126, 0, 0, 0, 0, 'reg'),
    ('reg-c6-k56',    4096,  1024, 2, 56, 0.200, 0, 0, 0, 0, 'reg'),
    ('reg-dense-d3',  4096,  1024, 3, 64, 0.400, 1, 0, 0, 0, 'reg'),
    ('reg-r0',        4096,  1024, 2, 64, 0.000, 0, 0, 0, 0, 'reg'),
    ('reg-bigr',      4096,  1024, 3, 64, 8.000, 0, 0, 0, 0, 'reg'),
    # ---- hit：c6 真身（kW），本包用 c4 的 (32,1024,o0,4,kScal) ----
    ('hit-k7-12k-4k',  4096, 12288, 2, 7, 0.126, 0, 0, 0, 0, 'hit'),
    ('hit-k7-12k-8k',  8191, 12288, 2, 7, 0.126, 0, 0, 0, 0, 'hit'),
    ('hit-k6-12k-4k',  4096, 12288, 2, 6, 0.126, 0, 0, 0, 0, 'hit'),
    ('hit-k6-16k-8k',  8191, 16384, 2, 6, 0.100, 0, 0, 0, 0, 'hit'),
    ('hit-k5-16k-4k',  4096, 16384, 2, 5, 0.126, 0, 0, 0, 0, 'hit'),
    ('hit-k5-32k-8k',  8191, 32768, 2, 5, 0.100, 0, 0, 0, 0, 'hit'),
    ('hit-k4-24k-4k',  4096, 24576, 2, 4, 0.126, 0, 0, 0, 0, 'hit'),
    ('hit-k3-49k-4k',  4096, 49152, 2, 3, 0.100, 0, 0, 0, 0, 'hit'),
    ('hit-k3-65k-6k',  6144, 65536, 2, 3, 0.100, 0, 0, 0, 0, 'hit'),
    ('hit-k7-131k-8k',  8191, 131072, 2, 7, 0.060, 0, 0, 0, 0, 'hit'),
    ('hit-k6-131k-8k',  8191, 131072, 2, 6, 0.060, 0, 0, 0, 0, 'hit'),
    ('hit-k7-24k-4k',  4096, 24576, 2, 7, 0.126, 0, 0, 0, 0, 'hit'),
    ('hit-k5-49k-4k',  4096, 49152, 2, 5, 0.100, 0, 0, 0, 0, 'hit'),
    # ---- kwleg：父包本来就收的 kW 形状（k∈[9,31]）——本包改了它的**布局**（stg/H->o1 ⇒ kScal）----
    ('kwleg-k9-16k',   4096, 16384, 2,  9, 0.126, 0, 0, 0, 0, 'kwleg'),
    ('kwleg-k15-32k',  8191, 32768, 2, 15, 0.100, 0, 0, 0, 0, 'kwleg'),
    ('kwleg-k17-24k',  6144, 24576, 2, 17, 0.100, 0, 0, 0, 0, 'kwleg'),
    ('kwleg-k25-65k',  4096, 65536, 2, 25, 0.060, 0, 0, 0, 0, 'kwleg'),
    # ---- fb：c6 kW 且父包也 fail-closed（父包 k∈{3..7} 一律不进 CSR）----
    ('fb-k3-16k-4k',   4096, 16384, 2, 3, 0.126, 0, 0, 0, 0, 'fb'),
    ('fb-k3-12k-4k',   4096, 12288, 2, 3, 0.126, 0, 0, 0, 0, 'fb'),
    ('fb-k5-16k-6k',   6144, 16384, 2, 5, 0.126, 0, 0, 0, 0, 'fb'),
    ('fb-k4-12k-8k',   8191, 12288, 2, 4, 0.126, 0, 0, 0, 0, 'fb'),
    ('fb-k6-12k-8k',   8191, 12288, 2, 6, 0.126, 0, 0, 0, 0, 'fb'),
    # ---- fc：两边都 fail-closed ----
    ('fc-k3-12k-8k',   8192, 12288, 2, 3, 0.126, 0, 0, 0, 0, 'fc'),
]


def bn40():
    print()
    print('== C. bn=40（判题拓扑）三臂对拍：G=父包标量链 / P=父包 CSR / N=本包 CSR ==')
    k_par = os.path.join(KD, PAR, 'op_kernel', 'radius.cpp')
    exG = v22.compose40('G', k_par, 'G')
    exP = v22.compose40('C', k_par, 'P')
    exN = v22.compose40('C', K_NEW, 'N', instrument=True)
    bad = 0
    print('  %-16s %-4s %-4s %-4s %-6s %-9s %s'
          % ('case', 'kind', 'okP', 'okN', 'Σnq', 'unwritten', '判定'))
    for (name, n, m, d, k, r, f16, ign, same, hot, kind) in CASES:
        args = ['%d' % n, '%d' % m, '%d' % d, '%d' % k, '%.6f' % r,
                '%d' % f16, '%d' % ign, '%d' % same, '%d' % hot]
        rg, _sg, _ag, _cg = v22.run40(exG, name, args)
        rp, _sp, sm_p, _cp = v22.run40(exP, name, args)
        rn, _sn, sm_n, cm_n = v22.run40(exN, name, args)
        chk = []
        if rg is None or rp is None or rn is None:
            print('  %-16s 运行失败 G=%s P=%s N=%s' % (name, bool(rg), bool(rp), bool(rn)))
            bad += 1
            continue
        okN = sm_n['ok'] if sm_n else -1
        okP = sm_p['ok'] if sm_p else -1
        # 三臂的正确性：N 与 G 必须逐字节相同（G = 标量链 = 语义基准）
        if rn != rg:
            chk.append('N!=G')
        if kind == 'reg' and rp != rn:
            chk.append('P!=N(回归)')
        if sm_n is None:
            chk.append('汇总行缺')
        else:
            if sm_n['nqsum'] != m:
                chk.append('Σnq=%d!=m' % sm_n['nqsum'])
            if sm_n['unw0'] or sm_n['unw1']:
                chk.append('unwritten=%d/%d' % (sm_n['unw0'], sm_n['unw1']))
        if okN not in (0, 40):
            chk.append('okN=%d 非 0/40（40 核不一致！）' % okN)
        if kind == 'hit':
            if okN != 40:
                chk.append('应进 CSR 却 okN=%d' % okN)
            if cm_n is None or cm_n['allc'] < 80:
                chk.append('CIDFOLD 调用不足')
            elif cm_n['alll'] != n + m:
                chk.append('lane=%d!=n+m' % cm_n['alll'])
            if d == 2 and cm_n and cm_n['dd3c'] != 0:
                chk.append('D2 走了 dd3')
        elif kind in ('reg', 'kwleg'):
            if okN != okP:
                chk.append('okN=%d != okP=%d' % (okN, okP))
            if rp != rg:
                chk.append('P!=G')
            if kind == 'kwleg':
                if okN != 40:
                    chk.append('legacy kW 应仍进 CSR 却 okN=%d' % okN)
                if rp != rn:
                    chk.append('P!=N（布局改了，输出必须仍相同）')
        else:                      # fb / fc ⇒ 本包必须 40 核一致退回
            if okN != 0:
                chk.append('应退回却 okN=%d' % okN)
        cid = '-' if cm_n is None else 'cid %d/%d' % (cm_n['allc'], cm_n['alll'])
        print('  %-16s %-4s %-4d %-4d %-6d %-9s %s   %s'
              % (name, kind, okP, okN, sm_n['nqsum'] if sm_n else -1,
                 ('%d/%d' % (sm_n['unw0'], sm_n['unw1'])) if sm_n else '-',
                 'OK' if not chk else '<< ' + ' '.join(chk), cid))
        if chk:
            bad += 1
    print('  C 段：%s（%d/%d）' % ('OK' if bad == 0 else '%d 项失败' % bad, len(CASES) - bad, len(CASES)))
    return bad


def main():
    print('=' * 108)
    print('%s 门禁（父包 %s；kW 档 = 准入 [9,31]->[3,63] + 布局钉 c4）' % (PKG, PAR))
    print('=' * 108)
    bad = 0
    bad += sec_static()
    bad += sec_layout()
    bad += bn40()
    if WANT_SUITE:
        print()
        print('== D. 常设门 29 用例复刻（本包 vs 本包，A==B 自比）==')
        bad += v22.suite29()
    if not KEEP:
        for f in os.listdir(OUTD):
            if f.startswith('_tu'):
                try:
                    os.remove(os.path.join(OUTD, f))
                except OSError:
                    pass
    print()
    if bad == 0:
        print('RESULT: PASS   (静态红线 + kW 布局解析式 + host/kernel 准入同形 + bn=40 三臂对拍 %d 例)'
              % len(CASES))
    else:
        print('RESULT: FAIL   (%d 项不合格)' % bad)
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
