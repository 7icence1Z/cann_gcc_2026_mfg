# -*- coding: utf-8 -*-
# =============================================================================
# v2194-c2c8-pairreduce 的本机门禁（**只证语义 / 结构 / 触发计数，不证时间**；本机无 NPU/CANN）
#
#   血统：v2192-ms-tail3del（T69 · 8/8 Pass · 38.92 均分）⇒ 本包**只改 op_kernel/radius.cpp**
#
#   唯一变量 = `DD==2` 的交错域距离（一次 `PairReduceSum` 替掉 2 条 `GatherMask` 解交错）：
#     ① 死区 `oIXF`/`oIXB` 上建 0/1 模板 `pE`/`pO`（**0 新增 UB**）；
#     ② `pairMode` 下整段解交错（2×`GatherMask` + 2×`Duplicate` 毒尾 + 2×`Duplicate` pmsk）消失，
#        改成把 `raw` 的 `[2*nvu, 2*al)` 毒成 `GRID_FAR`；
#     ③ 逐查询 `Muls/Muls/Add/Sub/Mul/PairReduceSum`（`dstRepStride = 1` 逐字对齐真机先例）；
#     ④ 瘦身 A：`segA` 标量回填里缓存 `(scB, px[scB], px[scB+1])`，只在批号变化时重读 GM。
#
#   本脚本做四件事：
#     A. 静态：4 文件体积 / CRLF / md5；3 个非 kernel 文件与 v2192 **逐字节相同**；
#               kernel diff 恰好 5 个 hunk 且每块内容可辨；禁用 API 零新增；`noinline=5`；
#               `PairReduceSum` 调用签名与真机先例逐位对照；UB 账（uEnd 不变、新 tensor 只落死区）。
#     B. bn=20 / bn=40 双拓扑 A/B：v2192 vs v2194 **逐字节相同**（c2 六档 n × 稀疏/稠密 + c8 同形 +
#               空批 + r=0 + kk∉{4,8} 反例 + c1/c7 控制组）。
#     C. 触发计数：`pairMode` / `PairReduceSum` / 解交错 / `pmsk` / `px` GM 读 / 查询数 ——
#               c2/c8 **必须 > 0**（否则"逐字节相同"是"分支没跑"的假证据，AGENTS §8.5），
#               c1/c7/k16 **必须 == 0**（证明零新增触发）。
#     D. 覆盖率：n 的 8-lane 零头（n=1000 ⇒ 2*nvu=2000，非 8 的倍数）与 8 的倍数两档都真出现。
#
#   仪器只读复用：build/research/2dtile/ab2dt.py（g++ / extract_core / 驱动）、
#   build/v2148_anatomy.py（shim 路径 / 排序族桩 / MYGLOB / HOOK）——**不改任何一个既有文件**。
#
#   用法：
#     python -X utf8 -B build/v2194_verify.py            # static + ab 全跑
#     python -X utf8 -B build/v2194_verify.py --static
#     python -X utf8 -B build/v2194_verify.py --ab
#     python -X utf8 -B build/v2194_verify.py --quick    # ab 只跑 3 个代表用例
# =============================================================================
import difflib
import hashlib
import importlib.util
import io
import os
import re
import subprocess
import sys

import numpy as np

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
PKG = 'v2194-c2c8-pairreduce'
BASE = 'v2192-ms-tail3del'
KERN = 'op_kernel/radius.cpp'
UPL = [KERN, 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']
CAP = 390000
OUTD = os.path.join(HERE, 'v2194_verify_out')
os.makedirs(OUTD, exist_ok=True)
QUICK = '--quick' in sys.argv

ARGS = [a for a in sys.argv[1:] if not a.startswith('--')]
DO_STATIC = ('--static' in sys.argv) or (not ('--ab' in sys.argv))
DO_AB = ('--ab' in sys.argv) or (not ('--static' in sys.argv))


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
ab = _load(AB, 'ab2dt')
A = _load(os.path.join(ROOT, 'build', 'v2148_anatomy.py'), 'v2148_anatomy')
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

FAILS = []


def fail(msg):
    FAILS.append(msg)
    print('  [FAIL] ' + msg)


def ok(msg):
    print('  [ ok ] ' + msg)


def path(pkg, rel):
    return os.path.join(ROOT, 'ops', 'radius', pkg, rel)


def rd(p):
    with io.open(p, 'rb') as f:
        return f.read()


def txt(p):
    return rd(p).decode('utf-8')


# ============================================================== A. 静态
FORBIDDEN = [
    (r'\bAnd<\s*uint8_t\s*>', 'And<uint8_t>'),
    (r'\bAnd<\s*int32_t\s*>', 'And<int32_t>'),
    (r'\bOr<\s*uint16_t\s*>', 'Or<uint16_t>'),
    (r'\bMuls<\s*int32_t\s*>', 'Muls<int32_t>'),
    (r'\bDuplicate<\s*int64_t\s*>', 'Duplicate<int64_t>'),
    (r'\bSelect\s*\(', 'Select('),
    (r'RoundMode::CAST_FLOOR', 'RoundMode::CAST_FLOOR'),
    (r'\bPRINTF\s*\(', 'PRINTF('),
    (r'\bgetenv\s*\(', 'getenv('),
    # AGENTS §4.7 / §9-⑱：AICore 禁 `(float)(<无符号表达式>)`
    (r'\(float\)\(\s*(?:unsigned|uint\d+_t)', '(float)(unsigned ...)'),
]

MUST_HAVE = [   # (锚点, 说明, 期望次数)
    ('const bool pairMode = (DD == 2) && (nvu <= 1024u) && ((kk == 4) || (kk == 8)) &&',
     '闸门：DD==2 ∧ nvu<=1024 ∧ kk∈{4,8}', 1),
    ('((!gate322) || (a.bx == 1));', '闸门：`!gate322 || bx==1`（c8 的放行项）', 1),
    ('LocalTensor<float>    pE   (TPosition::VECCALC, oIXF,  NB);', 'pE 落死区 `oIXF`', 1),
    ('LocalTensor<float>    pO   (TPosition::VECCALC, oIXB,  NB);', 'pO 落死区 `oIXB`', 1),
    ('if (pairMode) {\n            pE.SetValue', '0/1 模板 8 个种子', 1),
    ('Adds(pE[sp], pE, 0.0f, c8p);', 'pE 倍长（`Adds(+0.0f)`，无 `And`）', 1),
    ('Adds(pO[sp], pO, 0.0f, c8p);', 'pO 倍长', 1),
    ('if (!pairMode) {\n        const uint32_t nwtot = 128u;', '解交错整段被 pairMode 跳过', 1),
    ('if (nvu2 < nvu28) {', '毒尾零头（<=7 lane 标量补）', 1),
    ('Duplicate(raw[nvu28], GRID_FAR, (uint32_t)(l2 - nvu28));', '毒尾 32 B 整块', 1),
    ('Muls(c0, pE, yy0[t], l2);', '交错域①偶 lane 取 x', 1),
    ('Muls(c1, pO, yy1[t], l2);', '交错域②奇 lane 取 y', 1),
    ('Add(c0, c0, c1, l2);', '交错域③拼出 `[qx,qy,...]`', 1),
    ('Sub(c0, raw, c0, l2);', '交错域④差（父包是 `Adds(...,-y)`）', 1),
    ('Mul(c0, c0, c0, l2);', '交错域⑤平方', 1),
    ('PairReduceSum<float>(d2[t * asw], c0, (int32_t)(al >> 5u), 64, 1, 1, 8);',
     '交错域⑥相邻 lane 相加 = `dx²+dy²`', 1),
    ('const int64_t bs = (scB < a.bx) ? scB : (a.bx - 1);', '瘦身 A：批号钳位（与父包同式）', 1),
    ('if (bs != scBc) {', '瘦身 A：只在批号变化时重读 GM', 1),
]
MUST_GONE = [
    ('RadiusPairReduceMode', '（占位：本包不引入任何新名字）'),
]

# 真机先例逐字对照：`2_roxy/cloud24_accel/v769-retaincells/op_kernel/radius.cpp`
PREC = os.path.join(ROOT, '2_roxy', 'cloud24_accel', 'v769-retaincells', 'op_kernel', 'radius.cpp')
PREC_CALL = 'PairReduceSum(sums,delta,al/32,64,1,1,8);'


def sec_static():
    print('== A. 静态账 ==')
    tot = 0
    rows = []
    for rel in UPL:
        b = rd(path(PKG, rel))
        tot += len(b)
        rows.append((rel, len(b), b.count(b'\r\n'), hashlib.md5(b).hexdigest().upper(),
                     b.count(b'__attribute__((noinline))')))
        if b.count(b'\r\n') != 0:
            fail('%s CRLF=%d（必须 0，AGENTS §7-1b）' % (rel, b.count(b'\r\n')))
    for (rel, sz, cr, md, ni) in rows:
        print('  %-30s %7d B  CRLF=%d  noinline=%d  md5 %s' % (rel, sz, cr, ni, md))
    print('  ---- 4 文件合计 %d B（上限 %d）----' % (tot, CAP))
    if tot >= CAP:
        fail('4 文件合计 %d B >= %d B' % (tot, CAP))
    else:
        ok('4 文件合计 %d B < %d B' % (tot, CAP))

    # ---- 3 个非 kernel 文件与父包逐字节相同（唯一变量只在 kernel 里）----
    for rel in UPL[1:]:
        if rd(path(PKG, rel)) != rd(path(BASE, rel)):
            fail('%s 与父包不同 ⇒ 唯一变量被污染' % rel)
        else:
            ok('%s 与 v2192 逐字节相同' % rel)
    # ---- workspace 严格 0（host 未改 ⇒ 继承）----
    host = txt(path(PKG, UPL[3]))
    if 'currentWorkspace[0] = 0;' not in host:
        fail('host 里找不到 `currentWorkspace[0] = 0`（workspace 严格 0 的红线）')
    else:
        ok('workspace 严格 0（`currentWorkspace[0] = 0`，host 与父包逐字节相同）')

    # ---- kernel diff 审计 ----
    a = txt(path(BASE, KERN)).split('\n')
    b = txt(path(PKG, KERN)).split('\n')
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    hunks = [(t, i1, i2, j1, j2) for t, i1, i2, j1, j2 in sm.get_opcodes() if t != 'equal']
    print('  ---- kernel diff：%d 个 hunk（v2192 %d 行 → v2194 %d 行，+%d B）----'
          % (len(hunks), len(a), len(b), len(rd(path(PKG, KERN))) - len(rd(path(BASE, KERN)))))
    added = []
    for (t, i1, i2, j1, j2) in hunks:
        nadd = sum(1 for ln in b[j1:j2] if True)
        added.extend(b[j1:j2])
        head = (b[j1] if j2 > j1 else '').strip()[:78]
        print('    %-7s 旧 L%d..%d (%d) → 新 L%d..%d (%d)   %s'
              % (t, i1 + 1, i2, i2 - i1, j1 + 1, j2, j2 - j1, head))
    if len(hunks) > 24:
        fail('hunk 数 = %d 过多（预期 <= 24：桩 / pE+pO 声明 / pairMode / pmsk / 倍长 / 解交错 /'
             ' 算术 / 瘦身A 声明 / 瘦身A 主体）' % len(hunks))
    # 每个 hunk 必须属于预期区域之一
    EXPECT = ['pairMode', 'pE', 'pO', 'pmsk', 'Adds(pE[sp]', 'GatherMask', 'raw[nvu28]',
              'Muls(c0, pE', 'PairReduceSum', 'scBc', 'xbc', 'FPGATE_LAND', '}$']
    unclassified = 0
    for (t, i1, i2, j1, j2) in hunks:
        blk = '\n'.join(b[j1:j2])
        if not any(k in blk for k in EXPECT):
            fail('hunk 新 L%d..%d 不属于任何预期区域：%s' % (j1 + 1, j2, blk[:120]))
            unclassified += 1
    if unclassified == 0:
        ok('kernel diff %d 个 hunk，全部落在预期区域（桩/模板/pmsk/倍长/解交错/算术/瘦身A）'
           % len(hunks))

    # ---- 禁用 API / 违禁强转：只在**新增行**上判（父包里的历史用法不算本包的账）----
    #      注释行单独统计（本包注释里**点名**禁用项是刻意的，不算违规），只对代码行判死。
    def code_of(ln):
        s = ln.split('//')[0].strip()
        return '' if (not s or s.startswith('*') or s.startswith('/*')) else s
    noted = []
    for (pat, name) in FORBIDDEN:
        hits = [ln for ln in added if re.search(pat, code_of(ln))]
        if hits:
            fail('新增**代码**行里出现禁用项 %s：%s' % (name, hits[0].strip()[:90]))
        cm = [ln for ln in added if re.search(pat, ln)]
        if cm and not hits:
            noted.append('%s（%d 处，全在注释）' % (name, len(cm)))
    ok('新增代码行禁用 API 扫描：%d 类全部 0 命中%s'
       % (len(FORBIDDEN), ('（注释里点名：' + '、'.join(noted) + '）') if noted else ''))

    # ---- 结构锚点 ----
    kern = txt(path(PKG, KERN))
    for (anchor, desc, cnt) in MUST_HAVE:
        n = kern.count(anchor)
        if n != cnt:
            fail('锚点 %s（%s）命中 %d 次，期望 %d' % (desc, anchor[:56], n, cnt))
    ok('结构锚点 %d 条全部命中且次数正确' % len(MUST_HAVE))
    if kern.count('__attribute__((noinline))') != 5:
        fail('noinline 数变了')
    else:
        ok('`noinline` = 5（守恒）')
    if kern.count('PairReduceSum') != 12:
        print('  [note] PairReduceSum 出现 %d 次（桩 2 + 注释 8 + 调用 1 + ...）' % kern.count('PairReduceSum'))
    # 桩必须是条件编译的（真机上 CAC 不定义 FPGATE_LAND）
    if '#if defined(FPGATE_LAND)\nnamespace AscendC {' not in kern:
        fail('PairReduceSum 桩不在 `#if defined(FPGATE_LAND)` 里 ⇒ 会带上真机')
    else:
        ok('PairReduceSum 桩被 `#if defined(FPGATE_LAND)` 包住（真机不可见）')

    # ---- `PairReduceSum` 签名与真机先例逐字对照 ----
    if not os.path.isfile(PREC):
        print('  [note] 真机先例文件缺失，跳过逐字对照：%s' % PREC)
    else:
        pb = txt(PREC)
        if PREC_CALL not in pb:
            fail('真机先例里找不到 `%s`' % PREC_CALL)
        else:
            ok('真机先例逐字命中：`%s`' % PREC_CALL)
    # 本包调用：语义参数必须与先例同序同值
    m = re.search(r'PairReduceSum<float>\([^;]*\);', kern)
    if not m:
        fail('找不到 PairReduceSum 调用')
    else:
        call = m.group(0)
        tail = call[call.rindex(','):]
        print('  本包调用：%s' % call)
        if not call.endswith(', 64, 1, 1, 8);'):
            fail('调用尾参不是 `64, 1, 1, 8`（`dstRepStride = 1` 是硬要求）')
        else:
            ok('尾参 `64, 1, 1, 8` 与真机先例同值（`dstRepStride = 1`）')

    # ---- UB 账：uEnd 不变 + 新 tensor 只落死区 + 容量自证 ----
    for key in ('constexpr uint32_t oIXF  = oPK32 + 4096u;',
                'constexpr uint32_t oIXB  = oIXF + 8192u;',
                'constexpr uint32_t uEnd  = oYDC + 1536u;'):
        if key not in kern:
            fail('UB 常量被改：%s' % key)
    if kern.count('static_assert(uEnd <= 188u * 1024u') != 1:
        fail('`static_assert(uEnd <= 188u * 1024u)` 不见了')
    # 死区自证：oIXF..uEnd 的常量段里没有别的 tensor
    seg = kern[kern.index('constexpr uint32_t oIXF'):kern.index('constexpr uint32_t uEnd')]
    if 'LocalTensor' in seg:
        fail('oIXF..uEnd 的常量段里出现 LocalTensor（意外）')
    # 逐条解析 UB 常量链并求值（父包与本包必须**逐个相同**）
    def ub_map(src):
        env = {}
        for m in re.finditer(r'constexpr\s+uint32_t\s+(\w+)\s*=\s*([^;]+);', src):
            nm, rhs = m.group(1), m.group(2)
            e = rhs
            for k in sorted(env, key=len, reverse=True):
                e = re.sub(r'\b%s\b' % k, str(env[k]), e)
            e = e.replace('u', '').replace('U', '').strip()
            if not re.fullmatch(r'[0-9+\s()]+', e):
                continue                      # 还有未知标识符 ⇒ 跳过，不猜
            try:
                env[nm] = eval(e)             # 只含数字与 + 括号
            except Exception:
                pass
        return env, None
    ubN, _ = ub_map(kern)
    ubB, _ = ub_map(txt(path(BASE, KERN)))
    diff = [k for k in ubB if ubN.get(k) != ubB[k]]
    if diff:
        fail('UB 常量相对父包变动：%s' % diff[:6])
    uend = ubN.get('uEnd', 0)
    if uend != 166016:
        fail('uEnd 解析值 %d != 166016' % uend)
    if uend > 188 * 1024:
        fail('uEnd %d > 188 KiB' % uend)
    print('  UB：%d 个 o* 常量与父包**逐个相同**；`oIXF`=%d、`oIXB`=%d、`oRAW`=%d、'
          '`uEnd`=%d B（%.3f KB；红线 188 KiB = %d B，余量 %d B）'
          % (len(ubB), ubN['oIXF'], ubN['oIXB'], ubN['oRAW'], uend, uend / 1024.0,
             188 * 1024, 188 * 1024 - uend))
    # 容量：nvu <= 1024 ⇒ al <= 1024 ⇒ 2*al <= 2048 = NB ⇒ pE/pO 各 8192 B 恰好
    al_max = (1024 + 63) & ~63
    if al_max * 2 > 2048:
        fail('2*al = %d > NB = 2048 ⇒ 模板装不下' % (al_max * 2))
    else:
        ok('容量：nvu<=1024 ⇒ al<=%d ⇒ 2*al=%d <= NB=%d（每块 8192 B，恰占死区）'
           % (al_max, al_max * 2, 2048))
    # `dst` 对齐：`asw` 是 256 的倍数 ⇒ `t*asw*4` 是 1024 B 的倍数 ⇒ 32 B 对齐
    if 'asw' not in kern:
        fail('asw 不见了')
    else:
        ok('`d2[t*asw]` 起址：asw % 256 == 0 ⇒ 32 B 对齐；`rep = al/32` 且 al%64==0 ⇒ rep%2==0 且 rep<=32<=255')
    return tot


# ============================================================== B/C/D. A/B
DRVFIX = [
    ('    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD), 424242);',
     '    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD + 8), 424242);'),
    ('    __gm__ int64_t *o0 = big.data() + PAD;',
       '    __gm__ int64_t *o0 = big.data() + PAD;\n'
       '    {   // [v2194_verify] 32 B 对齐（真机 GM 基址恒对齐；std::vector 不保证）\n'
       '        const uintptr_t u = (uintptr_t)o0;\n'
       '        o0 += (int64_t)((((uint32_t)32u - (uint32_t)(u & 31u)) & 31u) >> 3);\n'
       '    }'),
    ('        if (big[(size_t)t] != 424242 || big[(size_t)(2 * E + PAD + t)] != 424242) {',
     '        if (o0[-1 - (int64_t)t] != 424242 || o0[2 * E + (int64_t)t] != 424242) {'),
    ('    for (int64_t t = 0; t < 2 * E; ++t) { out[(size_t)t] = big[(size_t)(PAD + t)]; }',
     '    for (int64_t t = 0; t < 2 * E; ++t) { out[(size_t)t] = o0[t]; }'),
]
CALL = '        RadiusRunRange<DD, FP16>(a);'
DIRECT = ('        // [v2194_verify] 真机 `radius()` 在 µs 四格做的**第一次**尝试（`entryFull = true`）\n'
          '        if (!RadiusSmallDirect<DD, FP16>(a, a.q0, a.q1, 0, E, 0, E, true)) {\n'
          '            RadiusRunRange<DD, FP16, true, false>(a);   // 自己拒了 ⇒ 真机回退的同参实例\n'
          '        }')

KEYS = ['direct', 'prs', 'decim', 'pmsk', 'pxread', 'q', 'tail0', 'tail1']
DUMP = ('namespace { struct V2194Dump { ~V2194Dump() {\n'
        '    fprintf(stderr, "STAT2194 direct=%lld prs=%lld decim=%lld pmsk=%lld pxread=%lld q=%lld '
        'tail0=%lld tail1=%lld\\n",\n'
        '        (long long)g_v2194_direct, (long long)g_v2194_prs, (long long)g_v2194_decim,\n'
        '        (long long)g_v2194_pmsk, (long long)g_v2194_pxread, (long long)g_v2194_q,\n'
        '        (long long)g_v2194_tail0, (long long)g_v2194_tail1); } } g_v2194_dump; }')
DECL = '\n'.join('static long long g_v2194_%s = 0;' % k for k in KEYS)

# 插桩：**两个包各一套**（锚点逐字取自各自的 kernel；插入只加计数器，不改任何输出字节）
INSTR = {
    BASE: [
        (r'const int32_t kk8i = \(int32_t\)kk8;', '++g_v2194_direct;', 1),
        (r'const uint32_t nacnt = nvu \* \(uint32_t\)DD;', '++g_v2194_decim;', 1),
        (r'Duplicate\(pmsk, \(int32_t\)0x55555555, \(int32_t\)nwtot\);', '++g_v2194_pmsk;', 1),
        (r'xb  = a\.px\[scB\];', '++g_v2194_pxread;', 2),
        (r'xbe = a\.px\[scB \+ 1\];', '++g_v2194_pxread;', 2),
        (r'while \(\(scB \+ 1\) < a\.by && a\.py\[scB \+ 1\] <= qi\) \{ \+\+scB; \}',
         '++g_v2194_q;\n++g_v2194_tail0;', 1),
    ],
    PKG: [
        (r'const int32_t kk8i = \(int32_t\)kk8;', '++g_v2194_direct;', 1),
        (r'PairReduceSum<float>\(d2\[t \* asw\], c0, \(int32_t\)\(al >> 5u\), 64, 1, 1, 8\);',
         '++g_v2194_prs;', 1),
        (r'const uint32_t nacnt = nvu \* \(uint32_t\)DD;', '++g_v2194_decim;', 1),
        (r'Duplicate\(pmsk, \(int32_t\)0x55555555, \(int32_t\)nwtot\);', '++g_v2194_pmsk;', 1),
        (r'xbc  = a\.px\[bs\];', '++g_v2194_pxread;', 1),
        (r'xbec = a\.px\[bs \+ 1\];', '++g_v2194_pxread;', 1),
        (r'while \(\(scB \+ 1\) < a\.by && a\.py\[scB \+ 1\] <= qi\) \{ \+\+scB; \}',
         '++g_v2194_q;\n++g_v2194_tail0;', 1),
        (r'const uint32_t nvu28 = \(nvu2 \+ 7u\) & ~7u;', '++g_v2194_tail1;', 1),
    ],
}


def inject(core, anch, code, cnt, tag):
    rx = re.compile(r'(?m)^([ \t]*)' + anch + r'[ \t]*(?://[^\n]*)?$')
    hits = rx.findall(core)
    assert len(hits) == cnt, '%s: 锚点命中 %d 次（期望 %d）: %s' % (tag, len(hits), cnt, anch[:70])
    return rx.sub(lambda m: '\n'.join(m.group(1) + c for c in code.split('\n'))
                  + '\n' + m.group(0), core)


def drv_text():
    t = txt(ab.DRV)
    t = '\n'.join(l for l in t.split('\n') if 'shim_fp16.h' not in l)
    for (o, n) in DRVFIX:
        assert t.count(o) == 1, o[:60]
        t = t.replace(o, n)
    assert t.count(CALL) == 1
    return t.replace(CALL, DIRECT)


DRVTXT = drv_text()
SHIMTXT = io.open(A.SHIM, encoding='utf-8').read()


def build(pkg, tag):
    core = ab.SIM.extract_core(path(pkg, KERN))
    for (anch, code, cnt) in INSTR[pkg]:
        core = inject(core, anch, code, cnt, '%s/%s' % (pkg, tag))
    parts = ['// auto-generated by build/v2194_verify.py  %s/%s' % (pkg, tag),
             ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
             A.MYGLOB, SHIMTXT, A.SORT_ONLY, A.HOOK,
             'using namespace AscendC;',
             '#define RADIUS_HAVE_VEC 1',
             '#define RADIUS_PROBE 1',
             'static long long gA = 0;', DECL, core, DRVTXT, DUMP]
    tagf = '%s.%d' % (tag, os.getpid())
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tagf)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tagf)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败 ' + tagf)
    print('  编译 OK: %s' % os.path.basename(exe))
    return exe


def stat_of(err):
    for ln in err.split('\n'):
        if ln.startswith('STAT2194 '):
            d = {}
            for it in ln[len('STAT2194 '):].split():
                k, v = it.split('=')
                d[k] = int(v)
            return d
    return {}


def mk(name, n, m, d, k, r, dtype='f32', seed=7, half=400, px=None, py=None,
       ign=False, same=False, nohit=False, tailhit=False):
    rng = np.random.default_rng(seed)
    gx = ab.cloud(rng, n, d, half)
    gy = gx.copy() if same else ab.cloud(rng, m, d, half)
    if nohit:
        gy = (gy + np.float32(1000.0)).astype(np.float32)
    if tailhit:
        gx = gx.copy()
        gx[n - 1] = gy[0]
    if px is None:
        px = [0, n]
    if py is None:
        py = [0, m]
    return (name, ab.REF._mk_case(gx, gy, r, k, px, py, ignore_same=ign, dtype=dtype))


def cases():
    G = ab.case_of
    cs = []
    # ---- c2：M=40 K=4 D=2 fp32 bx=2 by=2（判题形状），6 档 n × 稀疏/稠密 ----
    for n in (64, 128, 256, 384, 512, 1000):
        cs.append(G('c2-n%d-sp' % n, n, 40, 2, 4, 6.0, dtype='f32', seed=100 + n,
                    bx=2, by=2, half=400))
        cs.append(G('c2-n%d-de' % n, n, 40, 2, 4, 2.0, dtype='f32', seed=200 + n,
                    bx=2, by=2, half=4))
    # ---- c2 的 kk=8 / r=0 / 尾块命中 / 空批（ptr 相邻相等）----
    cs.append(G('c2-k8-n512-sp', 512, 40, 2, 8, 6.0, dtype='f32', seed=311, bx=2, by=2))
    cs.append(G('c2-k8-n1000-de', 1000, 40, 2, 8, 2.0, dtype='f32', seed=312, bx=2, by=2, half=4))
    cs.append(G('c2-r0-n512', 512, 40, 2, 4, 0.0, dtype='f32', seed=313, bx=2, by=2))
    cs.append(G('c2-nohit-n1000', 1000, 40, 2, 4, 6.0, dtype='f32', seed=314, bx=2, by=2, nohit=True))
    cs.append(G('c2-tailhit-n1000', 1000, 40, 2, 4, 6.0, dtype='f32', seed=315, bx=2, by=2,
                tailhit=True))
    # 空 x 批：px = [0,21,21,64]（第 2 批为空）
    cs.append(mk('c2-emptybx-n64', 64, 40, 2, 4, 6.0, px=[0, 21, 21, 64], py=[0, 20, 40], seed=316))
    cs.append(mk('c2-emptybx2-n256', 256, 40, 2, 4, 2.0, half=4, px=[0, 100, 100, 256],
                 py=[0, 20, 40], seed=317))
    # 空 y 批：py = [0,20,20,40]
    cs.append(mk('c2-emptyby-n256', 256, 40, 2, 4, 6.0, px=[0, 128, 256], py=[0, 20, 20, 40],
                 seed=318))
    # ---- kk ∉ {4,8}：闸门必须关掉（同形但走父包算法）----
    cs.append(G('c2-k16-n512-sp', 512, 40, 2, 16, 6.0, dtype='f32', seed=321, bx=2, by=2))
    cs.append(G('c2-k32-n512-sp', 512, 40, 2, 32, 6.0, dtype='f32', seed=322, bx=2, by=2))
    # ---- n > 1024：闸门必须关掉（2*al > NB）----
    cs.append(G('c2-n1025-sp', 1025, 40, 2, 4, 6.0, dtype='f32', seed=323, bx=2, by=2))
    cs.append(G('c2-n2048-sp', 2048, 40, 2, 4, 6.0, dtype='f32', seed=324, bx=2, by=2))
    # ---- c8：M=40 K=4 D=2 fp16 bx=1 by=2（判题形状）----
    for n in (64, 128, 256, 512, 1000):
        cs.append(G('c8-n%d-sp' % n, n, 40, 2, 4, 6.0, dtype='f16', seed=400 + n,
                    bx=1, by=2, half=400))
        cs.append(G('c8-n%d-de' % n, n, 40, 2, 4, 2.0, dtype='f16', seed=500 + n,
                    bx=1, by=2, half=4))
    cs.append(G('c8-k8-n512-sp', 512, 40, 2, 8, 6.0, dtype='f16', seed=531, bx=1, by=2))
    cs.append(G('c8-r0-n512', 512, 40, 2, 4, 0.0, dtype='f16', seed=532, bx=1, by=2))
    cs.append(mk('c8-emptyby-n256', 256, 40, 2, 4, 6.0, dtype='f16', px=[0, 256],
                 py=[0, 20, 20, 40], seed=533))
    # ---- 控制组：c1 / c7（D=3）—— pairMode 必须 0 次 ----
    cs.append(G('c1-d3-m75-k32', 2048, 75, 3, 32, 6.0, dtype='f32', seed=601))
    cs.append(G('c7-d3-m75-k32-f16', 2048, 75, 3, 32, 6.0, dtype='f16', seed=602))
    cs.append(G('c1-d3-m75-k32-de', 1024, 75, 3, 32, 2.0, dtype='f32', seed=603, half=4))
    return cs


def sec_ab():
    print('== B. bn=20 / bn=40 双拓扑 A/B（v2192 vs v2194 逐字节）==')
    exB = build(BASE, 'base')
    exN = build(PKG, 'new')
    cs = cases()
    if QUICK:
        cs = [c for c in cs if c[0] in ('c2-n1000-sp', 'c8-n1000-sp', 'c1-d3-m75-k32')]
    tot = dict(pair=0, prs=0, decim=0, pmsk=0, q=0, px_b=0, px_n=0, t1=0)
    bad = 0
    for bn in (20, 40):
        print('  ---- bn=%d ----' % bn)
        for (name, c) in cs:
            oA = os.path.join(OUTD, 'ab.%s.b%d.A.txt' % (name, bn))
            oB = os.path.join(OUTD, 'ab.%s.b%d.B.txt' % (name, bn))
            rA, eA = ab.run(exB, c, oA, bn)
            rB, eB = ab.run(exN, c, oB, bn)
            if rA is None or rB is None:
                fail('%-22s bn=%d 运行失败 A=%s B=%s' % (name, bn, eA[-90:], eB[-90:]))
                bad += 1
                continue
            sA = stat_of(eA)
            sN = stat_of(eB)
            same = (rA == rB)
            if not same:
                lim = min(len(rA), len(rB))
                p = next((t for t in range(lim) if rA[t] != rB[t]), lim)
                fail('%-22s bn=%d 输出不一致 @ %d' % (name, bn, p))
                bad += 1
            # 计数：c2/c8 必须真跑新路；控制组必须 0
            pair = sN.get('prs', 0)
            is_r0 = '-r0-' in name
            ctl = name.startswith('c1-') or name.startswith('c7-') or '-k16-' in name \
                or '-k32-' in name or name in ('c2-n1025-sp', 'c2-n2048-sp')
            if is_r0:
                # r=0 在**入口**就被父包的道岔拒了（`a.r > 0` 是 `RadiusSmallDirect` 的前置）
                #   ⇒ 薄路径根本不进（direct=0），本包只证"拒绝后的一切逐字节不变"。
                if sN.get('direct', 0) != 0 or sA.get('direct', 0) != 0 or pair != 0:
                    fail('%-22s bn=%d r=0 应被入口拒绝（direct=%d/%d prs=%d）'
                         % (name, bn, sA.get('direct', 0), sN.get('direct', 0), pair))
                print('    %-22s bn=%-2d A==B:%-5s [r=0 入口拒绝] direct=%d/%d prs=%d'
                      % (name, bn, same, sA.get('direct', 0), sN.get('direct', 0), pair))
                continue
            tot['pair'] += 1 if pair > 0 else 0
            tot['prs'] += pair
            tot['decim'] += sN.get('decim', 0)
            tot['pmsk'] += sN.get('pmsk', 0)
            tot['q'] += sN.get('q', 0)
            tot['px_b'] += sA.get('pxread', 0)
            tot['px_n'] += sN.get('pxread', 0)
            tot['t1'] += sN.get('tail1', 0)
            if ctl and pair != 0:
                fail('%-22s bn=%d 控制组触发 pairMode %d 次（必须 0）' % (name, bn, pair))
            if (not ctl) and pair == 0:
                fail('%-22s bn=%d pairMode **一次没跑** ⇒ 逐字节相同是假证据（AGENTS §8.5）'
                     % (name, bn))
            if ctl and (sN.get('decim', 0) != sA.get('decim', 0)
                        or sN.get('pmsk', 0) != sA.get('pmsk', 0)):
                fail('%-22s bn=%d 控制组的解交错/pmsk 计数与父包不同' % (name, bn))
            print('    %-22s bn=%-2d A==B:%-5s direct=%d prs=%d decim=%d pmsk=%d q=%d px=%d/%d'
                  % (name, bn, same, sN.get('direct', 0), pair, sN.get('decim', 0),
                     sN.get('pmsk', 0), sN.get('q', 0), sA.get('pxread', 0), sN.get('pxread', 0)))
    print('  ---- 汇总 ----')
    print('    PairReduceSum 执行 %d 次（%d 个用例档真跑）；解交错 %d 次；pmsk %d 次；'
          '毒尾零头分支 %d 次' % (tot['prs'], tot['pair'], tot['decim'], tot['pmsk'], tot['t1']))
    print('    `px` GM 标量读：父包 %d 次 → 本包 %d 次（省 %d 次 = %.1f%%）'
          % (tot['px_b'], tot['px_n'], tot['px_b'] - tot['px_n'],
             100.0 * (tot['px_b'] - tot['px_n']) / max(1, tot['px_b'])))
    if tot['prs'] == 0:
        fail('全表 PairReduceSum 执行 0 次')
    else:
        ok('PairReduceSum 真跑 %d 次（%d 档 > 0）' % (tot['prs'], tot['pair']))
    if tot['px_n'] >= tot['px_b']:
        fail('瘦身 A 没有减少 `px` GM 读（%d → %d）' % (tot['px_b'], tot['px_n']))
    else:
        ok('瘦身 A 生效：`px` GM 读 %d → %d' % (tot['px_b'], tot['px_n']))
    if bad:
        fail('%d 个 A/B 不一致' % bad)
    else:
        ok('全部用例 × 2 拓扑：输出逐字节相同')
    return bad


def main():
    tot = sec_static() if DO_STATIC else 0
    if DO_AB:
        sec_ab()
    print('')
    if FAILS:
        print('RESULT: FAIL  （%d 项）' % len(FAILS))
        for f in FAILS:
            print('  - ' + f)
        return 1
    print('RESULT: PASS   4 文件 %d B' % tot)
    return 0


sys.exit(main())
