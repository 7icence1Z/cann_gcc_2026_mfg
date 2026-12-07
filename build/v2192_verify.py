# -*- coding: utf-8 -*-
# =============================================================================
# v2192-ms-tail3del 的本机门禁（**只证语义与结构账，不证时间**；本机无 NPU/CANN）
#
#   血统：v2188-c3-bulkarm（T66：c3 −1.8 µs、us4 零代码税）
#        ＋ v2177-s5-tail3del（定长尾三连删：as=al64 / bulk=&~7 / cst[28]）
#
#   唯一变量 = v2177 的 5 个 hunk（4 替换 + 1 插入），**原样**叠到 v2188 上：
#     ① cst[28]：组内 `u.cOff.GetValue(sCell[s])` 由 3·nsl 次降到 nsl 次（2 个消费点复用它）；
#     ② bulk = ccnt & ~7（fp16 staging Cast 粒度 16→8 lane = 32 B）；
#     ③ as = al（al = al64 恒 64 lane 对齐 ⇒ 去掉 ceil256 padding）。
#
#   本脚本做四件事：
#     A. 静态：4 文件体积/CRLF/md5；3 个非 kernel 文件与 v2188 逐字节相同；
#              kernel 与 v2188 恰好 5 hunk、与 v2136→v2177 的 5 hunk **old/new 逐行相同**；
#              v2177→v2192 只剩 v2188 的那 1 hunk（证明「删 qsArm 兜底」没被移植冲掉）；
#              noinline=5 / PipeBarrier<PIPE_V>=283 / PipeBarrier<PIPE_ALL>=131 守恒；
#              禁用 API 不新增；workspace=0；32 B 对齐穷举 0 违约。
#     B. bn=40 全量 A/B：c3（fp16 D=2 K=64）、c4（fp32 D=2 K=64 ignSame）、c5（fp16 D=3 K=64）、
#              c6、以及新增的 al64/ccnt 余数边界档；两包输出 2·M·K 个 int64 **逐字节相同**。
#     C. 机制插桩：在**新包** TU 的 as / TbB / bulk / cst 四处插 `MechHook`，
#              打印每用例计数并断言 as_eq_al == as_calls、as_ne_al == 0、saved_lanes > 0、
#              TbB_calls > 0、TbB>1 > 0、bulk_calls > 0、bulk_tail_ge8 > 0、cst_groups > 0。
#     D. 覆盖率：al64%256 的 4 个余数类、ccnt%16 的 0 / 1–7 / 8–15 三类都真出现。
#
#   仪器全部只读复用：build/research/2dtile/ab2dt.py（g++ / extract_core）、
#   build/v2117_probe.py（shim / 排序族桩）、build/v2148_anatomy.py（MYGLOB/HOOK/patch_shim）、
#   build/v2188_verify.py（DRV 驱动 / 用例表 / 解析器；本脚本只对它做字符串打补丁，不改文件）。
#
#   用法：
#     python -X utf8 -B build/v2192_verify.py              # static + ab 全跑
#     python -X utf8 -B build/v2192_verify.py --static
#     python -X utf8 -B build/v2192_verify.py --ab
#     python -X utf8 -B build/v2192_verify.py --ab c3j     # 只跑名字含子串的用例
# =============================================================================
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
PKG = 'v2192-ms-tail3del'
BASE = 'v2188-c3-bulkarm'          # 父包（A/B 基准）
TAIL = 'v2177-s5-tail3del'         # 机制来源
ORIG = 'v2136-c2-thin-unlock'      # v2177 的父包（三方对账）
KERN = 'op_kernel/radius.cpp'
UPL = [KERN, 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']
CAP = 390000
OUTD = os.path.join(HERE, 'v2192_verify_out')
os.makedirs(OUTD, exist_ok=True)

# ---- 只读复用 v2188 门禁里的驱动/仪器（它自己 import 了 ab2dt 与 v2148_anatomy）----
_spec = importlib.util.spec_from_file_location('_v88', os.path.join(HERE, 'v2188_verify.py'))
v88 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(v88)
A = v88.A
ab = v88.ab
NR, NC, CN = v88.NR, v88.NC, v88.CN


def ppath(pkg, rel):
    return os.path.join(ROOT, 'ops', 'radius', pkg, rel)


def rd(p):
    return io.open(p, 'rb').read()


def md5b(b):
    return hashlib.md5(b).hexdigest()


def lines_of(p):
    raw = rd(p)
    assert b'\r' not in raw, p + ' 含 CR'
    return raw.decode('utf-8').split('\n')


def hunks(a, b):
    import difflib
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    return [(tag, i1, i2, j1, j2) for tag, i1, i2, j1, j2 in sm.get_opcodes() if tag != 'equal']


# ===================================================================== A. 静态
MUST_HAVE = [
    'int32_t cst[28];',
    'cst[s] = u.cOff.GetValue((uint32_t)sCell[s]);',
    'const int32_t cstart = cst[s];',
    'const int32_t bulk = ccnt & ~7;',
    'const int32_t as = (al > 0u) ? (int32_t)al : 256;',
]
MUST_GONE = [
    'const int32_t bulk = ccnt & ~15;',
    'const int32_t as = (int32_t)((al + 255u) & ~255u);',
]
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
N_PIPE_V = 283
N_PIPE_ALL = 131


def align_proof():
    """穷举 32 B 对齐：as=al64 的槽宽/掩码字；bulk=&~7 的写长/尾/不重叠/staging 源。"""
    bad = []
    n_as = 0
    for dd in (2, 3):
        for al64 in range(64, NMAX[dd] + 1, 64):
            a_s = al64 if al64 > 0 else 256
            if a_s != al64:
                bad.append('as(%d)=%d != al64' % (al64, a_s))
            if a_s % 8 != 0:
                bad.append('as=%d not 32B' % a_s)
            if a_s % 32 != 0:
                bad.append('as=%d mask-word %d not int' % (a_s, a_s // 32))
            if a_s % 64 != 0:
                bad.append('as=%d not 64-lane' % a_s)
            if a_s > PCAP:
                continue
            TbB = min(16, PCAP // a_s)
            for nb in range(1, TbB + 1):
                w = nb * a_s
                if w > PCAP:
                    bad.append('w=%d > pcap' % w)
                for tq in range(nb):
                    if tq * a_s + al64 > w:
                        bad.append('slot %d over w' % tq)
                n_as += 1
    n_cc = 0
    for ccnt in range(0, NMAX[3] + 1):
        bulk = ccnt & ~7
        if bulk % 8 != 0:
            bad.append('bulk(%d)=%d not 8' % (ccnt, bulk))
        if ccnt - bulk > 7:
            bad.append('tail(%d)=%d > 7' % (ccnt, ccnt - bulk))
        need = (ccnt + 15) & ~15
        dof = 0
        so = 0
        for _ in range(4):
            nxt_dof = dof + ((ccnt + 7) & ~7)
            if dof % 8 != 0:
                bad.append('dof(%d) not 8 (32B)' % dof)
            if dof + bulk > nxt_dof:
                bad.append('cast [%d,%d) overlaps next @%d' % (dof, dof + bulk, nxt_dof))
            if so % 16 != 0:
                bad.append('hPl[%d] not 32B' % so)
            if so + bulk > so + need:
                bad.append('read over staging block')
            so += need
            dof = nxt_dof
            n_cc += 1
    old_pad = sum(1 for al64 in range(64, 1089, 64) if ((al64 + 255) & ~255) != al64)
    return n_as, n_cc, old_pad, bad


def sec_static():
    print('=' * 118)
    print('① 静态门：体积 / CRLF / md5 / 三方 hunk 审计 / 守恒计数 / 32 B 对齐穷举')
    print('=' * 118)
    bad = 0
    total = 0
    print('  %-34s %9s %5s %34s %s' % ('file', 'bytes', 'CRLF', 'md5', 'vs %s' % BASE))
    for rel in UPL:
        raw = rd(ppath(PKG, rel))
        braw = rd(ppath(BASE, rel))
        crlf = raw.count(b'\r\n') + raw.count(b'\r') - raw.count(b'\r\n')
        total += len(raw)
        same = (raw == braw)
        if raw.count(b'\r') != 0:
            bad += 1
        if rel != KERN and not same:
            bad += 1
        print('  %-34s %9d %5d %34s %s' % (rel, len(raw), raw.count(b'\r'),
                                           md5b(raw), 'IDENTICAL' if same else ('DIFF(kernel)' if rel == KERN else 'DIFF <<<')))
    print('  %-34s %9d      （上限 %d ⇒ 余 %d）' % ('合计', total, CAP, CAP - total))
    if total >= CAP:
        bad += 1
        print('  !!! 体积越界')

    # --- 三方 hunk 审计 ---
    L_o = lines_of(ppath(ORIG, KERN))
    L_t = lines_of(ppath(TAIL, KERN))
    L_b = lines_of(ppath(BASE, KERN))
    L_n = lines_of(ppath(PKG, KERN))
    h_tail = hunks(L_o, L_t)      # v2136 -> v2177：5 个
    h_new = hunks(L_b, L_n)       # v2188 -> v2192：应为同样的 5 个
    h_back = hunks(L_t, L_n)      # v2177 -> v2192：应只剩 v2188 那 1 个
    print('\n  三方 hunk 审计：')
    print('    v2136→v2177  hunk=%d ； v2188→v2192  hunk=%d ； v2177→v2192  hunk=%d'
          % (len(h_tail), len(h_new), len(h_back)))
    if len(h_tail) != 5 or len(h_new) != 5:
        bad += 1
        print('    !!! hunk 数不是 5')
    else:
        for k, (h1, h2) in enumerate(zip(h_tail, h_new)):
            _, i1, i2, j1, j2 = h1
            _, p1, p2, q1, q2 = h2
            ok_old = (L_o[i1:i2] == L_b[p1:p2])
            ok_new = (L_t[j1:j2] == L_n[q1:q2])
            if not (ok_old and ok_new):
                bad += 1
            print('    #%d %-8s v2188 L%-5d→L%-5d  old/new 逐行%s' %
                  (k, h1[0], p1 + 1, q1 + 1, '一致' if (ok_old and ok_new) else '不一致 <<<'))
            if k == 0:
                print('         + %s' % L_n[q1].strip())
            elif k == 1:
                print('         − %s' % L_b[p1].strip())
                print('         + %s' % L_n[q1].strip())
    if len(h_back) != 1:
        bad += 1
        print('    !!! v2177→v2192 不是「只剩 v2188 那 1 个」：%d' % len(h_back))
    else:
        tag, i1, i2, j1, j2 = h_back[0]
        ok = (tag == 'replace' and (i2 - i1, j2 - j1) == (1, 2)
              and L_t[i1].startswith('            if (qsArm) { spOK = false; }')
              and L_n[j1].startswith('            // [v2188] 保留 spOK：')
              and L_n[j1 + 1].startswith('            //         改为优先走整池排序'))
        if not ok:
            bad += 1
        print('    ✓ v2177→v2192 只剩 v2188 的 −1/+2（L%d）：%s' %
              (i1 + 1, 'OK' if ok else 'FAIL <<<'))

    # --- 机制存在 / 旧形态消失 / 消费点计数 ---
    txt = '\n'.join(L_n)
    print('\n  机制锚点：')
    for s in MUST_HAVE:
        hit = s in txt
        if not hit:
            bad += 1
        print('    %s  %s' % ('✓' if hit else '!!!', s[:78]))
    for s in MUST_GONE:
        hit = s in txt
        if hit:
            bad += 1
        print('    %s  旧形态已消失：%s' % ('✓' if not hit else '!!!', s[:70]))
    n_cst = len(re.findall(r'const int32_t cstart = cst\[s\];', txt))
    n_par = len(re.findall(r'const int32_t cstart = u\.cOff\.GetValue', txt))
    n_rd = len(re.findall(r'u\.cOff\.GetValue', txt))
    print('    cst[s] 复用点 %d / 2（x/y 面 + j 面）；残留 cstart 直读 %d / 1（!f16s 面）；'
          'cOff.GetValue 总出现 %d（=1 组内预读 +1 残留）' % (n_cst, n_par, n_rd))
    if n_cst != 2 or n_par != 1 or n_rd != 2:
        bad += 1
        print('    !!! 消费点计数不符')

    # --- 守恒计数（不许顺手删屏障 / 改 noinline）---
    print('\n  守恒计数（本包 / 父包）：')
    for nm, pat, want in (('noinline', r'__attribute__\(\(noinline\)\)', 5),
                          ('PipeBarrier<PIPE_V>', r'PipeBarrier<PIPE_V>', N_PIPE_V),
                          ('PipeBarrier<PIPE_ALL>', r'PipeBarrier<PIPE_ALL>', N_PIPE_ALL)):
        cn = len(re.findall(pat, txt))
        cb = len(re.findall(pat, '\n'.join(L_b)))
        ok = (cn == cb == want)
        if not ok:
            bad += 1
        print('    %-22s %4d / %4d  期望 %d  %s' % (nm, cn, cb, want, 'OK' if ok else '!!!'))

    # --- 禁用 API 不新增 ---
    print('\n  禁用构造计数（本包 / 父包）：')
    for pat, nm in FORBIDDEN:
        cn = len(re.findall(pat, txt))
        cb = len(re.findall(pat, '\n'.join(L_b)))
        flag = 'OK' if cn <= cb else 'NEW!'
        if cn > cb:
            bad += 1
        print('    %-26s %4d / %4d  %s' % (nm, cn, cb, flag))

    # --- workspace=0（host 逐字节继承）---
    host = io.open(ppath(PKG, 'op_host/radius.cpp'), encoding='utf-8', newline='').read()
    ws = re.findall(r'currentWorkspace\[0\]\s*=\s*0', host)
    print('\n  workspace=0 字面量：%d 处（host 与 v2188 逐字节相同）' % len(ws))
    if not ws:
        bad += 1

    # --- 32 B 对齐穷举 ---
    n_as, n_cc, old_pad, abad = align_proof()
    print('\n  32 B 对齐穷举：`as=al64` 枚举 %d 组 (dd,al64,nb)（as%%8/%%32/%%64==0、nb·as≤pcap、'
          'tq·as+al≤w）；`bulk=ccnt&~7` 枚举 %d 个 (ccnt,4 run)（写长%%8、尾<8、dof 32 B 对齐、'
          '不重叠、staging 源 32 B）；违约 %d' % (n_as, n_cc, len(abad)))
    print('  对照父包：`as=ceil256(al)` 在 al64∈[64,1088] 里 %d/16 档有 padding；'
          '`bulk=&~15` 的标量尾 0–15 ⇒ 本包 0–7' % old_pad)
    if abad:
        bad += 1
        for s in abad[:8]:
            print('    !!! %s' % s)

    print('\nRESULT: %s   (静态：%d 项失败)' % ('PASS' if bad == 0 else 'FAIL', bad))
    return bad == 0


# ===================================================================== B/C. 动态
# 机制插桩槽位（g_mech[24]）
MECH_NM = ['as_calls', 'as_eq_al', 'as_ne_al', 'saved_lanes',
           'TbB_calls', 'TbB_sum', 'TbB_gt1',
           'bulk_calls', 'bulk_tail_ge8', 'bulk_tail_nz', 'bulk_sum', 'ccnt_sum',
           'cst_groups', 'cst_nsl',
           'al_r0', 'al_r64', 'al_r128', 'al_r192',
           'cc_r0', 'cc_r1to7', 'cc_r8to15', '', '', 'w_sum']

MECH_GLOB = r'''
static thread_local long long g_mech[24] = {0};
inline void MechHook(int id, long long v) { g_mech[id] += v; }
'''

DRV = v88.DRV
assert DRV.count('static long long g_pbT[40 * 16];') == 1
DRV = DRV.replace('static long long g_pbT[40 * 16];',
                  'static long long g_pbT[40 * 16];\nstatic long long g_mechT[40 * 24];')
assert DRV.count('for (int i = 0; i < 16; ++i) { g_pbT[t * 16 + i] = g_pb[i]; }') == 1
DRV = DRV.replace('for (int i = 0; i < 16; ++i) { g_pbT[t * 16 + i] = g_pb[i]; }',
                  'for (int i = 0; i < 16; ++i) { g_pbT[t * 16 + i] = g_pb[i]; }\n'
                  '            for (int i = 0; i < 24; ++i) { g_mechT[t * 24 + i] = g_mech[i]; }')
assert DRV.count('long long nqsum = 0, PB[16] = {0}, REG[8][16];') == 1
DRV = DRV.replace('long long nqsum = 0, PB[16] = {0}, REG[8][16];',
                  'long long nqsum = 0, PB[16] = {0}, REG[8][16], MM[24] = {0};')
assert DRV.count('for (int i = 0; i < 16; ++i) { PB[i] += g_pbT[t * 16 + i]; }') == 1
DRV = DRV.replace('for (int i = 0; i < 16; ++i) { PB[i] += g_pbT[t * 16 + i]; }',
                  'for (int i = 0; i < 16; ++i) { PB[i] += g_pbT[t * 16 + i]; }\n'
                  '        for (int i = 0; i < 24; ++i) { MM[i] += g_mechT[t * 24 + i]; }')
_old = ('    for (int i = 0; i < 16; ++i) { std::printf(" %s=%lld", NM[i], PB[i]); }\n'
        '    std::printf("\\n");')
assert DRV.count(_old) == 1
DRV = DRV.replace(_old,
                  '    for (int i = 0; i < 16; ++i) { std::printf(" %s=%lld", NM[i], PB[i]); }\n'
                  '    std::printf(" MECH=");\n'
                  '    for (int i = 0; i < 24; ++i) { std::printf(i ? ",%lld" : "%lld", MM[i]); }\n'
                  '    std::printf("\\n");')

CASES = list(v88.CASES) + [
    # ---- 追加：al64 / ccnt 余数边界（c3 fp16 D=2 K=64 判题形状，只扫 r 改池密度）----
    ('c3-f16-r05',   16384, 1252, 2, 64, 0.05, 0, 0, 1),
    ('c3-f16-r07',   16384, 1252, 2, 64, 0.07, 0, 0, 1),
    ('c3-f16-r09',   16384, 1252, 2, 64, 0.09, 0, 0, 1),
    ('c3-f16-r11',   16384, 1252, 2, 64, 0.11, 0, 0, 1),
    ('c3-f16-r15',   16384, 1252, 2, 64, 0.15, 0, 0, 1),
    ('c3-f16-n8k',    8192,  640, 2, 64, 0.126, 0, 0, 1),
    ('c3-d3-f16-r05', 32768, 2048, 3, 64, 0.05, 0, 0, 1),
    ('c3-d3-f16-r09', 32768, 2048, 3, 64, 0.09, 0, 0, 1),
    ('c4j-f32-k64-r07', 20480, 22272, 2, 64, 0.07, 1, 0, 0),
]
C4NAMES = tuple(v88.C4NAMES) + ('c4j-f32-k64-r07',)

# 机制断言门槛（累加全用例）
MECH_GATE = {
    'as_calls': 1, 'TbB_calls': 1, 'TbB_gt1': 1, 'bulk_calls': 1,
    'bulk_tail_ge8': 1, 'saved_lanes': 1, 'cst_groups': 1,
}


def compose(kernel, tag, mech):
    shim = A.patch_shim(io.open(A.SHIM, encoding='utf-8').read())
    core = ab.SIM.extract_core(kernel)
    core = A._sub1(core,
                   'for (int32_t k = 0; k < count; ++k) { dst.SetValue((uint32_t)k, (int64_t)src.GetValue((uint32_t)k)); }',
                   'for (int32_t k = 0; k < count; ++k) { dst.p[k] = (int64_t)src.p[k]; }', 'cast64')
    core = A._sub1(core,
                   'for (int32_t k = 0; k < count; ++k) { dst.SetValue((uint32_t)k, (int32_t)src.GetValue((uint32_t)k)); }',
                   'for (int32_t k = 0; k < count; ++k) { dst.p[k] = (int32_t)src.p[k]; }', 'cast32')
    if mech:
        # ③ as = al
        core = A._sub1(core, 'const int32_t as = (al > 0u) ? (int32_t)al : 256;',
                       'const int32_t as = (al > 0u) ? (int32_t)al : 256;\n'
                       '                MechHook(0, 1);\n'
                       '                MechHook(1, (as == (int32_t)al) ? 1 : 0);\n'
                       '                MechHook(2, (as != (int32_t)al) ? 1 : 0);\n'
                       '                MechHook(14 + (int32_t)((al >> 6) & 3u), 1);', 'mech_as')
        # 省下的 padding lane：ceil256(al)-al，乘 nb
        core = A._sub1(core, 'const int32_t w = nb * as;',
                       'MechHook(3, (long long)nb * (long long)((((uint32_t)al + 255u) & ~255u) - (uint32_t)al));\n'
                       '                    MechHook(23, (long long)nb * (long long)as);\n'
                       '                    const int32_t w = nb * as;', 'mech_w')
        # ① TbB
        core = A._sub1(core, 'if (TbB < 1) { TbB = 1; }',
                       'if (TbB < 1) { TbB = 1; }\n'
                       '                MechHook(4, 1);\n'
                       '                MechHook(5, TbB);\n'
                       '                MechHook(6, (TbB > 1) ? 1 : 0);', 'mech_tbb')
        # ② bulk = ccnt & ~7
        core = A._sub1(core, 'const int32_t bulk = ccnt & ~7;',
                       'const int32_t bulk = ccnt & ~7;\n'
                       '                            MechHook(7, 1);\n'
                       '                            MechHook(8, ((ccnt & 15) >= 8) ? 1 : 0);\n'
                       '                            MechHook(9, ((ccnt & 15) != 0) ? 1 : 0);\n'
                       '                            MechHook(10, bulk);\n'
                       '                            MechHook(11, ccnt);\n'
                       '                            MechHook(18, ((ccnt & 15) == 0) ? 1 : 0);\n'
                       '                            MechHook(19, (((ccnt & 15) >= 1) && ((ccnt & 15) < 8)) ? 1 : 0);\n'
                       '                            MechHook(20, ((ccnt & 15) >= 8) ? 1 : 0);', 'mech_bulk')
        # ① cst 预读执行次数
        core = A._sub1(core, 'int32_t s0 = 0, wrg = 0;',
                       'MechHook(12, 1);\n'
                       '                MechHook(13, nsl);\n'
                       '                int32_t s0 = 0, wrg = 0;', 'mech_cst')
    parts = [
        '// auto-generated by build/v2192_verify.py  %s' % tag,
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        A.MYGLOB, MECH_GLOB, shim, A.SORT_ONLY, A.HOOK,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        '#define RADIUS_PROBE 1',
        core, DRV,
    ]
    tagf = '%s.%d' % (tag, os.getpid())
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tagf)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tagf)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('compile failed: ' + tag)
    return exe


def run(exe, c, dump):
    argv = [exe, str(c[1]), str(c[2]), str(c[3]), str(c[4]), '%.6f' % c[5],
            str(c[6]), str(c[7]), str(c[8]), dump]
    p = subprocess.run(argv, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        return None, (p.stderr or '')[-400:]
    kv = {}
    m = re.search(r'RESULT (.*)', p.stdout)
    if not m:
        return None, 'no RESULT line'
    mm = re.search(r'\bMECH=([\d,]+)', m.group(1))
    mech = [int(x) for x in mm.group(1).split(',')] if mm else []
    rest = re.sub(r'\bMECH=[\d,]+', '', m.group(1))
    for it in rest.split():
        if '=' not in it:
            continue
        kk, vv = it.split('=', 1)
        kv[kk] = vv if kk == 'hash' else int(vv)
    reg = [[0] * NC for _ in range(NR)]
    for ln in p.stdout.split('\n'):
        if ln.startswith('REG') and ln[3:4].isdigit():
            reg[int(ln[3])] = [int(x) for x in ln.split()[1:]]
    kv['reg'] = reg
    kv['mech'] = mech
    return kv, (p.stderr or '')


def sec_ab(argv):
    print('')
    print('=' * 118)
    print('② bn=40 全量 A/B（判题 ms 四格拓扑）+ ③ 机制插桩')
    print('   仪器：40 线程真 SyncAll；逐查询分区 q0=m·bid/40；每包落盘 2·M·K 个 int64 逐字节比对')
    print('=' * 118)
    want = [a for a in argv if not a.startswith('--')]
    cases = [c for c in CASES if not want or any(w in c[0] for w in want)]
    ex_new = compose(ppath(PKG, KERN), 'new', True)
    ex_base = compose(ppath(BASE, KERN), 'base', False)
    print('  编译完成：2 个 TU（%s）' % os.path.basename(OUTD))
    bad = 0
    rows = []
    for c in cases:
        name = c[0]
        dn = os.path.join(OUTD, 'ab.%s.%s.bin' % (PKG, name))
        db = os.path.join(OUTD, 'ab.%s.%s.bin' % (BASE, name))
        ra, ea = run(ex_new, c, dn)
        rb, eb = run(ex_base, c, db)
        if ra is None or rb is None:
            bad += 1
            print('  %-16s RUN FAIL new=%s base=%s' % (name, (ea or '')[:50], (eb or '')[:50]))
            continue
        ba, bb = rd(dn), rd(db)
        ident = (ba == bb)
        exp = 2 * int(c[2]) * int(c[4]) * 8
        okc = (ra['ok'] == 40 and rb['ok'] == 40)
        nqsum_ok = (ra['nqsum'] == c[2] and rb['nqsum'] == c[2])
        g_ok = (ra['Gsum'] % 40 == 0 and ra['Gsum'] // 40 > 0)
        if not ident:
            bad += 1
        if not (okc and nqsum_ok and len(ba) == exp and len(bb) == exp):
            bad += 1
        if len(ra['mech']) != 24:
            bad += 1
            print('      !!! MECH 槽位数=%d（应 24）' % len(ra['mech']))
        rows.append((name, c, ra, rb, ident))
        print('  %-16s n=%-6d m=%-5d D=%d k=%-3d r=%.3f %s | %s bytes=%-9d md5=%s | ok=%d/%d Σqn=%d'
              % (name, c[1], c[2], c[3], c[4], c[5], 'f16' if c[8] else 'f32',
                 'IDENTICAL' if ident else 'DIFF <<<', len(ba), md5b(ba)[:12],
                 ra['ok'], rb['ok'], ra['nqsum']))
        if not (okc and nqsum_ok):
            print('      !!! ok/Σqn 不合：ok new=%d base=%d；Σqn new=%d base=%d'
                  % (ra['ok'], rb['ok'], ra['nqsum'], rb['nqsum']))
        if not g_ok:
            print('      !!! G 不是 40 核一致（Gsum=%d）' % ra['Gsum'])

    # ---- 机制计数明细 ----
    print('')
    print('  ③ 机制插桩（新包；40 核合计）。as_calls = 进入 spOK 查询批的次数；'
          'saved = 相对 ceil256 省下的 lane；TbB_gt1 = 多查询批真触发；')
    print('     bulk_calls = fp16 staging Cast 调用；tail_ge8 = ccnt%16∈[8,15]（改前会进标量尾的档）；'
          'cst_groups = cst[] 预读的组数')
    hdr = ('  %-16s | %8s %7s %8s %9s | %8s %8s | %9s %8s | %8s' %
           ('case', 'as_call', 'as!=al', 'saved', 'w_sum', 'TbB_call', 'TbB>1', 'bulk', 'tail>=8', 'cst_grp'))
    print(hdr)
    print('  ' + '-' * (len(hdr) - 2))
    TOT = [0] * 24
    c4_bad = 0
    for name, c, ra, rb, ident in rows:
        me = ra['mech']
        for i in range(24):
            TOT[i] += me[i]
        print('  %-16s | %8d %7d %8d %9d | %8d %8d | %9d %8d | %8d' %
              (name, me[0], me[2], me[3], me[23], me[4], me[6], me[7], me[8], me[12]))
        if name in C4NAMES and me[2] != 0:
            bad += 1
            print('      !!! c4 档 as != al')
    print('  %-16s | %8d %7d %8d %9d | %8d %8d | %9d %8d | %8d' %
          ('合计', TOT[0], TOT[2], TOT[3], TOT[23], TOT[4], TOT[6], TOT[7], TOT[8], TOT[12]))

    # ---- 机制断言 ----
    filtered = bool(want)
    print('')
    print('  ③b 机制断言：%s' % ('（FILTERED 子集运行 ⇒ 门槛只作参考，不判 FAIL）' if filtered else ''))
    for k in ('as_calls', 'TbB_calls', 'TbB_gt1', 'bulk_calls', 'bulk_tail_ge8',
              'saved_lanes', 'cst_groups'):
        i = MECH_NM.index(k)
        need = MECH_GATE[k]
        ok = TOT[i] >= need
        if not ok and not filtered:
            bad += 1
        print('    %-16s = %-12d 须 ≥ %-3d  %s' % (k, TOT[i], need, 'OK' if ok else ('n/a' if filtered else 'FAIL <<<')))
    ok = (TOT[2] == 0)
    if not ok:
        bad += 1
    print('    %-16s = %-12d 须 = 0       %s' % ('as_ne_al', TOT[2], 'OK' if ok else 'FAIL <<<'))
    ok = (TOT[1] == TOT[0] and TOT[0] > 0)
    if not ok:
        bad += 1
    print('    %-16s = %-12d == as_calls  %s' % ('as_eq_al', TOT[1], 'OK' if ok else 'FAIL <<<'))

    # ---- 余数覆盖 ----
    print('')
    print('  ③c 余数覆盖（al64%256 / ccnt%16）：')
    cls = [('al_r0', TOT[14]), ('al_r64', TOT[15]), ('al_r128', TOT[16]), ('al_r192', TOT[17]),
           ('cc_r0', TOT[18]), ('cc_r1to7', TOT[19]), ('cc_r8to15', TOT[20])]
    for nm, v in cls:
        print('    %-10s = %d' % (nm, v))
    al_nz = sum(1 for _, v in cls[:4] if v > 0)
    cc_nz = sum(1 for _, v in cls[4:] if v > 0)
    print('    ⇒ al64 余数类命中 %d/4（须 ≥3）；ccnt 余数类命中 %d/3（须 3）' % (al_nz, cc_nz))
    if (al_nz < 3 or cc_nz < 3) and not filtered:
        bad += 1
    # ③d 主格 c4（ignSame）专项：机制必须真跑、输出必须逐字节相同；
    #     结构账（lane/vecC/bar/nbMax）**预期会变**：as=al 变窄、bulk=&~7 变宽 ⇒ 不要求相等，只要求方向可解释。
    print('')
    print('  ③d 主格 c4（fp32 D=2 K≥64 ignSame）专项对账（结构账差异是机制的预期后果，只看输出与机制）：')
    for name, c, ra, rb, ident in rows:
        if name not in C4NAMES:
            continue
        me = ra['mech']
        dl = {k: (ra[k] - rb[k]) for k in v88.AB_KEYS if ra[k] != rb[k]}
        regdiff = sum(1 for r in range(NR) for cc in range(NC) if ra['reg'][r][cc] != rb['reg'][r][cc])
        ok = (ident and ra['hash'] == rb['hash'] and me[0] > 0 and me[2] == 0 and me[1] == me[0])
        if not ok:
            bad += 1
        print('    %-16s %s  as_call=%-5d saved=%-9d bulk=%-5d tail>=8=%-5d | lane=%d→%d (%+.2f%%) '
              'ΔvecC=%+d Δbar=%+d ΔnbMax=%+d ΔubR=%+d ΔubW=%+d regionΔ=%d'
              % (name, 'OK' if ok else 'FAIL <<<', me[0], me[3], me[7], me[8],
                 rb['lane'], ra['lane'],
                 100.0 * (ra['lane'] - rb['lane']) / max(1, rb['lane']),
                 dl.get('vecC', 0), dl.get('bar', 0), dl.get('nbMax', 0),
                 dl.get('ubR', 0), dl.get('ubW', 0), regdiff))
    tlb = sum(r[3]['lane'] for r in rows)
    tln = sum(r[2]['lane'] for r in rows)
    print('    -- 全部 %d 例合计 vector lane：父包 %d → 本包 %d（%+.2f%%）'
          % (len(rows), tlb, tln, 100.0 * (tln - tlb) / max(1, tlb)))

    print('')
    print('RESULT: %s   (%d 个用例，%d 个断言失败；输出逐字节相同 %d/%d)'
          % ('PASS' if bad == 0 else 'FAIL', len(rows), bad,
             sum(1 for r in rows if r[4]), len(rows)))
    return bad == 0


def main():
    want = [a for a in sys.argv[1:] if a.startswith('--')] or ['--static', '--ab']
    allok = True
    if '--static' in want:
        allok &= sec_static()
    if '--ab' in want:
        allok &= sec_ab([a for a in sys.argv[1:] if not a.startswith('--')])
    print('')
    print('#' * 118)
    print('TOTAL: %s' % ('PASS' if allok else 'FAIL'))
    print('注：本机无 NPU/CANN ⇒ 本脚本只证「与 v2188 逐字节语义等价 + 结构账 + 机制真触发 + 每核 ok/Σqn」，')
    print('    任何 µs / 收益一律 [UNVERIFIED]。')
    print('#' * 118)
    return 0 if allok else 1


if __name__ == '__main__':
    sys.exit(main())
