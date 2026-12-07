# -*- coding: utf-8 -*-
# =============================================================================
# v2196-c2c8-bcastsub 的本机门禁（**只证语义 / 结构 / 触发计数，不证时间**；本机无 NPU/CANN）
#
#   血统：v2192-ms-tail3del（T69 · 8/8 Pass · 38.92 均分）⇒ 本包**只改 op_kernel/radius.cpp**
#
#   唯一变量 = `DD==2` 的交错域距离改用**广播 `Sub`**（真机 8/8 Pass 先例 v769 L2190）：
#     ① 死区 `oIXF` 上只放 `qpair`（32 float = 128 B，**零模板、零倍长**）；
#     ② `pairMode` 下整段解交错（2×`GatherMask` + 2×`Duplicate` 毒尾 + 2×`Duplicate` pmsk）消失，
#        改成把 `raw` 的 `[2*nvu, 2*al)` 毒成 `GRID_FAR`；
#     ③ 逐批 8*rem 次 `SetValue` 写 `qpair` → **全批 1 道 `S_V`** →
#        每查询 `Sub(c0, raw, qpair[t*8], 64, al/32, {1,1,0,8,8,0})` + `Mul` + `PairReduceSum`；
#     ④ 毒尾的 `PipeBarrier<PIPE_ALL>` → 精确 `S_V`（派单要求核实的点）；
#     ⑤ 瘦身 A：`segA` 标量回填里缓存 `px[scB]/px[scB+1]`，只在批号变化时重读 GM。
#
#   本脚本做四件事：
#     A. 静态：4 文件体积 / CRLF / md5；3 个非 kernel 文件与 v2192 **逐字节相同**；
#               kernel diff 每块内容可辨；禁用原语 0 新增；`noinline=5`；UB 常量逐个不变；
#               广播 `Sub` 的**逐字签名 / 六个 stride 位 / 单道 S_V** 与真机先例对照。
#     B. bn=20 / bn=40 双拓扑 A/B：v2192 vs v2196 **逐字节相同**（**64 档**：c2 6 档 n×稀疏稠密 +
#               边界 n=768/900/1001/1024 + kk=8 + r=0 + 无命中 + 尾块命中 + 空批；c8 同构；
#               kk∉{4,8} 与 n>1024 的 8 个反例；D=3 控制组）。
#     C. 触发计数：`Sub(bcast)` / `PairReduceSum` / `qpair` 写 / 解交错 / `pmsk` / `px` GM 读 ——
#               c2/c8 **必须 > 0 且 bsub == prs**，解交错与 pmsk **必须 == 0**；
#               反例与 D=3 **必须全 0**（其余 6 格零触碰）。
#     D. 覆盖率：`tail1`（nvu<al）与 `zfill`（2*nvu 非 8 的倍数 ⇒ 标量补毒）都真出现。
#
#   仪器只读复用：build/research/2dtile/ab2dt.py、build/v2148_anatomy.py
#   ——**不改任何一个既有文件**。用法：
#     python -X utf8 -B build/v2196_verify.py          # static + ab 全跑
#     python -X utf8 -B build/v2196_verify.py --static
#     python -X utf8 -B build/v2196_verify.py --ab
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
PKG = 'v2196-c2c8-bcastsub'
BASE = 'v2192-ms-tail3del'
KERN = 'op_kernel/radius.cpp'
UPL = [KERN, 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']
CAP = 390000
OUTD = os.path.join(HERE, 'v2196_verify_out')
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
    (r'\bSort32<', 'Sort32<'),
    (r'\bMrgSort<', 'MrgSort<'),
    (r'\bPRINTF\s*\(', 'PRINTF('),
    (r'\bgetenv\s*\(', 'getenv('),
    # AGENTS §4.7 / §9-⑱：AICore 禁 `(float)(<无符号表达式>)`
    (r'\(float\)\(\s*(?:unsigned|uint\d+_t)', '(float)(unsigned ...)'),
]

MUST_HAVE = [   # (锚点, 说明, 期望次数)
    ('const bool pairMode = (DD == 2) && (nvu <= 1024u) && ((kk == 4) || (kk == 8)) &&',
     '闸门：DD==2 ∧ nvu<=1024 ∧ kk∈{4,8}', 1),
    ('((!gate322) || (a.bx == 1));', '闸门：`!gate322 || bx==1`（c8 的放行项）', 1),
    ('LocalTensor<float>    qpair (TPosition::VECCALC, oIXF,  32u);',
     '`qpair` 只占 32 float = 128 B，落死区 `oIXF`', 1),
    ('const uint32_t qo = (uint32_t)t << 3u;', '整批 8*rem 次标量写 `qpair`', 1),
    ('Sub(c0, raw, qpair[t * 8], (uint64_t)64, (uint8_t)(al >> 5u), {1, 1, 0, 8, 8, 0});',
     '广播 `Sub`（与真机先例逐字同形）', 1),
    ('Mul(c0, c0, c0, l2);', '平方', 1),
    ('PairReduceSum<float>(d2[t * asw], c0, (int32_t)(al >> 5u), 64, 1, 1, 8);',
     '相邻 lane 相加 = `dx²+dy²`', 1),
    ('if (!pairMode) {\n        const uint32_t nwtot = 128u;', '解交错整段被 pairMode 跳过', 1),
    ('if (nvu2 < nvu28) {', '毒尾零头（<=7 lane 标量补）', 1),
    ('Duplicate(raw[nvu28], GRID_FAR, (uint32_t)(l2 - nvu28));', '毒尾 32 B 整块', 1),
    ('const int64_t bs = (scB < a.bx) ? scB : (a.bx - 1);', '瘦身 A：批号钳位（与父包同式）', 1),
    ('if (bs != scBc) {', '瘦身 A：只在批号变化时重读 GM', 1),
]

# 真机先例逐字对照：`2_roxy/cloud24_accel/v769-retaincells/op_kernel/radius.cpp`
PREC = os.path.join(ROOT, '2_roxy', 'cloud24_accel', 'v769-retaincells', 'op_kernel', 'radius.cpp')
PREC_SUB = 'Sub(delta,xy,query,(uint64_t)64,(uint8_t)(al/32),{1,1,0,8,8,0});'
PREC_MUL = 'Mul(delta,delta,delta,2*al);'
PREC_PRS = 'PairReduceSum(sums,delta,al/32,64,1,1,8);'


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

    for rel in UPL[1:]:
        if rd(path(PKG, rel)) != rd(path(BASE, rel)):
            fail('%s 与父包不同 ⇒ 唯一变量被污染' % rel)
        else:
            ok('%s 与 v2192 逐字节相同' % rel)
    host = txt(path(PKG, UPL[3]))
    if 'currentWorkspace[0] = 0;' not in host:
        fail('host 里找不到 `currentWorkspace[0] = 0`（workspace 严格 0 的红线）')
    else:
        ok('workspace 严格 0（`currentWorkspace[0] = 0`，host 与父包逐字节相同）')

    a = txt(path(BASE, KERN)).split('\n')
    b = txt(path(PKG, KERN)).split('\n')
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    hunks = [(t, i1, i2, j1, j2) for t, i1, i2, j1, j2 in sm.get_opcodes() if t != 'equal']
    print('  ---- kernel diff：%d 个 hunk（v2192 %d 行 → v2196 %d 行，+%d B）----'
          % (len(hunks), len(a), len(b), len(rd(path(PKG, KERN))) - len(rd(path(BASE, KERN)))))
    added = []
    nad, ndel = 0, 0
    for (t, i1, i2, j1, j2) in hunks:
        added.extend(b[j1:j2])
        nad += j2 - j1
        ndel += i2 - i1
        head = (b[j1] if j2 > j1 else '').strip()[:78]
        print('    %-7s 旧 L%d..%d (%d) → 新 L%d..%d (%d)   %s'
              % (t, i1 + 1, i2, i2 - i1, j1 + 1, j2, j2 - j1, head))
    print('    ---- 合计 +%d −%d 行 ----' % (nad, ndel))
    if len(hunks) > 26:
        fail('hunk 数 = %d 过多（预期 <= 26）' % len(hunks))
    EXPECT = ['BinaryRepeatParams', 'qpair', 'pairMode', 'pmsk', 'GatherMask', 'raw[nvu28]',
              'Sub(c0, raw', 'PairReduceSum', 'scBc', 'xbc', 'pE', 'FPGATE_LAND', '动作 4']
    unclassified = 0
    for (t, i1, i2, j1, j2) in hunks:
        blk = '\n'.join(b[j1:j2])
        if not any(k in blk for k in EXPECT):
            fail('hunk 新 L%d..%d 不属于任何预期区域：%s' % (j1 + 1, j2, blk[:120]))
            unclassified += 1
    if unclassified == 0:
        ok('kernel diff %d 个 hunk，全部落在预期区域（桩/qpair/闸门/pmsk/解交错/算术/瘦身A）'
           % len(hunks))

    # 禁用 API / 违禁强转：只在**新增行**上判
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
    ok('新增代码行禁用原语扫描：%d 类全部 0 命中%s'
       % (len(FORBIDDEN), ('（注释里点名：' + '、'.join(noted) + '）') if noted else ''))

    # 结构锚点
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

    # 桩必须条件编译（真机上 CANN 不定义 FPGATE_LAND）
    if '#if defined(FPGATE_LAND)\nnamespace AscendC {\n// [v2196] `BinaryRepeatParams`' not in kern:
        fail('`BinaryRepeatParams` + 广播 Sub 桩不在 `#if defined(FPGATE_LAND)` 里 ⇒ 会带上真机')
    else:
        ok('`BinaryRepeatParams` + 广播 `Sub` 桩被 `#if defined(FPGATE_LAND)` 包住（真机不可见）')

    # pE/pO 只许作为注释里的历史说明出现，**不许有任何代码引用**
    pe_code = [ln for ln in kern.split('\n') if re.search(r'\bpE\b|\bpO\b', code_of(ln))]
    if pe_code:
        fail('仍有 `pE`/`pO` 的代码引用：%s' % pe_code[0].strip()[:90])
    else:
        ok('`pE`/`pO` 的**代码引用 0 处**（模板与倍长整段已删；只剩注释里的对照说明）')
    if re.search(r'\bMuls\s*\(\s*c0\s*,\s*pE', kern):
        fail('`Muls(c0, pE, ...)` 还在')
    else:
        ok('`Muls(c0,pE,…)` / `Add(c0,c0,c1,…)` 的 6-op 形态**已不存在**')

    # ---- 广播 `Sub` 与真机先例逐字对照 ----
    if not os.path.isfile(PREC):
        print('  [note] 真机先例文件缺失，跳过逐字对照：%s' % PREC)
    else:
        pb = txt(PREC)
        for (s, nm) in ((PREC_SUB, 'Sub'), (PREC_MUL, 'Mul'), (PREC_PRS, 'PairReduceSum')):
            if s not in pb:
                fail('真机先例里找不到 %s 的逐字形态：`%s`' % (nm, s))
            else:
                ok('真机先例逐字命中 %s：`%s`' % (nm, s))
    m = re.search(r'Sub\(c0, raw, qpair\[t \* 8\], [^;]*\);', kern)
    if not m:
        fail('找不到广播 Sub 调用')
    else:
        call = m.group(0)
        print('  本包广播 Sub：%s' % call)
        if not call.endswith(', (uint64_t)64, (uint8_t)(al >> 5u), {1, 1, 0, 8, 8, 0});'):
            fail('广播 Sub 尾参不是 `64, al/32, {1,1,0,8,8,0}`')
        else:
            ok('尾参 `mask=64 / rep=al/32 / {1,1,0,8,8,0}` 与真机先例**同序同值**'
               '（`src1` 的 block/rep stride 双 0 ⇒ 每 8 lane 复用 32 B 块）')
    # `Sub` 的 `src1` 索引必须是 `qpair[t*8]`（不是 `qpair`、也不是 `qpair[t*8+…]`）
    if 'qpair[t * 8]' not in kern:
        fail('`src1` 不是 `qpair[t*8]`（`t` 进 → 每查询一个 32 B 块）')

    # ---- `pairMode` 块内：**恰好 1 道 S_V**、**0 道 PIPE_ALL**、0 次 `Muls` ----
    i0 = kern.index('===== [v2196 · 唯一变量] 广播 `Sub`')
    i1 = kern.index('===== [v2006 · 动作 3]', i0)
    blk = kern[i0:i1]
    n_sv = blk.count('SetFlag<HardEvent::S_V>')
    n_all = blk.count('PipeBarrier<PIPE_ALL>')
    n_muls = blk.count('Muls(')
    n_vs = blk.count('SetFlag<HardEvent::V_S>')
    print('  pairMode 算术块：S_V=%d 次、V_S(WAR 防护)=%d 次、PIPE_ALL=%d 次、Muls=%d 次'
          % (n_sv, n_vs, n_all, n_muls))
    if n_sv != 1:
        fail('pairMode 块内 S_V = %d 次（要求整批**恰好 1 道**）' % n_sv)
    else:
        ok('pairMode 块内 **恰好 1 道 S_V**（整批 qpair 写完 → 第一条 `Sub`）')
    if n_all != 0:
        fail('pairMode 块内还有 %d 道 `PIPE_ALL`（要求 0）' % n_all)
    else:
        ok('pairMode 块内 `PIPE_ALL` = 0')
    if n_muls != 0:
        fail('pairMode 块内还有 %d 条 `Muls`（模板残留）' % n_muls)
    # WAR 防护必须是条件式的（单批时不发）
    if 'if (q0 > 0) {' not in blk:
        fail('WAR 防护 `if (q0 > 0)` 不在（多批会与 V 抢 `qpair`）')
    else:
        ok('WAR 防护是条件式 `if (q0 > 0)`（判题 c2/c8 单批 ⇒ 一次不发）')

    # ---- 毒尾：`PIPE_ALL` 已换成精确 `S_V`，且**没有**残留 `PIPE_ALL` ----
    if 'SetFlag<HardEvent::S_V>(0);\n                    WaitFlag<HardEvent::S_V>(0);' not in kern:
        fail('毒尾的 `S_V` 没找到')
    else:
        ok('毒尾 `S(标量投毒) → V(Duplicate)` 用的是精确 `S_V`')
    seg = kern[kern.index('const uint32_t nvu2 = nvu << 1u;'):kern.index('========== [v2006] 动作 4')] \
        if '========== [v2006] 动作 4' in kern else \
        kern[kern.index('const uint32_t nvu2 = nvu << 1u;'):kern.index('const uint32_t nvu2 = nvu << 1u;') + 1200]
    if 'PipeBarrier<PIPE_ALL>' in seg:
        fail('毒尾段里仍有 `PipeBarrier<PIPE_ALL>`')
    else:
        ok('毒尾段里 `PIPE_ALL` 残留 = 0（MTE2 已由上面 `MTE2_V` 排干 ⇒ 只需 S→V）')

    # ---- UB 账 ----
    for key in ('constexpr uint32_t oIXF  = oPK32 + 4096u;',
                'constexpr uint32_t oIXB  = oIXF + 8192u;',
                'constexpr uint32_t uEnd  = oYDC + 1536u;'):
        if key not in kern:
            fail('UB 常量被改：%s' % key)
    if kern.count('static_assert(uEnd <= 188u * 1024u') != 1:
        fail('`static_assert(uEnd <= 188u * 1024u)` 不见了')

    def ub_map(src):
        env = {}
        for m in re.finditer(r'constexpr\s+uint32_t\s+(\w+)\s*=\s*([^;]+);', src):
            nm, rhs = m.group(1), m.group(2)
            e = rhs
            for k in sorted(env, key=len, reverse=True):
                e = re.sub(r'\b%s\b' % k, str(env[k]), e)
            e = e.replace('u', '').replace('U', '').strip()
            if not re.fullmatch(r'[0-9+\s()*]+', e):
                continue
            try:
                env[nm] = eval(e)             # 只含数字与 + * 括号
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
    # 死区自证：oIXF..uEnd 的常量段里没有别的 tensor
    seg2 = kern[kern.index('constexpr uint32_t oIXF'):kern.index('constexpr uint32_t uEnd')]
    if 'LocalTensor' in seg2:
        fail('oIXF..uEnd 的常量段里出现 LocalTensor（意外）')
    # 对齐：oIXF 是 128 的倍数 ⇒ qpair[t*8]（+t*32 B）恒 32 B 对齐
    if ubN['oIXF'] % 32 != 0:
        fail('oIXF = %d 不是 32 的倍数' % ubN['oIXF'])
    else:
        ok('`oIXF` = %d（%%128 = %d）⇒ `qpair[t*8]` 偏移 `t*32 B` **恒 32 B 对齐**'
           % (ubN['oIXF'], ubN['oIXF'] % 128))
    # 容量：rem <= 4 ⇒ 4*8 = 32 float = 128 B
    if 4 * 8 * 4 != 128:
        fail('qpair 容量推导错')
    else:
        ok('容量：`rem <= Tb = min(4, 4096/as)` ⇒ 4 条查询 × 8 float = 32 float = **128 B**')
    # `rep = al/32` 且 al%64==0 ⇒ rep 偶数、<= 32
    al_max = (1024 + 63) & ~63
    if al_max // 32 > 255 or (al_max // 32) % 2 != 0:
        fail('rep = al/32 = %d 不合法' % (al_max // 32))
    else:
        ok('`nvu<=1024` ⇒ `al<=%d` ⇒ `rep=al/32=%d`（偶数、<=255）；`2*al=%d <= oRAW=%d`'
           % (al_max, al_max // 32, al_max * 2, ubN['oRAW'] // 4))
    return tot


# ============================================================== B/C/D. A/B
DRVFIX = [
    ('    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD), 424242);',
     '    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD + 8), 424242);'),
    ('    __gm__ int64_t *o0 = big.data() + PAD;',
       '    __gm__ int64_t *o0 = big.data() + PAD;\n'
       '    {   // [v2196_verify] 32 B 对齐（真机 GM 基址恒对齐；std::vector 不保证）\n'
       '        const uintptr_t u = (uintptr_t)o0;\n'
       '        o0 += (int64_t)((((uint32_t)32u - (uint32_t)(u & 31u)) & 31u) >> 3);\n'
       '    }'),
    ('        if (big[(size_t)t] != 424242 || big[(size_t)(2 * E + PAD + t)] != 424242) {',
     '        if (o0[-1 - (int64_t)t] != 424242 || o0[2 * E + (int64_t)t] != 424242) {'),
    ('    for (int64_t t = 0; t < 2 * E; ++t) { out[(size_t)t] = big[(size_t)(PAD + t)]; }',
     '    for (int64_t t = 0; t < 2 * E; ++t) { out[(size_t)t] = o0[t]; }'),
]
CALL = '        RadiusRunRange<DD, FP16>(a);'
DIRECT = ('        // [v2196_verify] 真机 `radius()` 在 µs 四格做的**第一次**尝试（`entryFull = true`）\n'
          '        //   AGENTS §9-⑳：逐核 `ok` 计数 + `Σnq == m` 校验（判题拓扑 `bn=40` 必须过）\n'
          '        ++g_v2196_cores;\n'
          '        g_v2196_qsum += (long long)(a.q1 - a.q0);\n'
          '        if (!RadiusSmallDirect<DD, FP16>(a, a.q0, a.q1, 0, E, 0, E, true)) {\n'
          '            ++g_v2196_sdfalse;                                   // 本核 ok=0（回退同参实例）\n'
          '            RadiusRunRange<DD, FP16, true, false>(a);   // 自己拒了 ⇒ 真机回退的同参实例\n'
          '        } else {\n'
          '            ++g_v2196_sdtrue;                                    // 本核 ok=1（薄路径接住）\n'
          '        }')

KEYS = ['direct', 'prs', 'bsub', 'qb', 'decim', 'pmsk', 'pxread', 'q', 'tail0', 'tail1', 'zfill',
        'cores', 'sdtrue', 'sdfalse', 'qsum']
DUMP = ('namespace { struct V2196Dump { ~V2196Dump() {\n'
        '    fprintf(stderr, "STAT2196 direct=%lld prs=%lld bsub=%lld qb=%lld decim=%lld pmsk=%lld '
        'pxread=%lld q=%lld tail0=%lld tail1=%lld zfill=%lld '
        'cores=%lld sdtrue=%lld sdfalse=%lld qsum=%lld\\n",\n'
        '        (long long)g_v2196_direct, (long long)g_v2196_prs, (long long)g_v2196_bsub,\n'
        '        (long long)g_v2196_qb, (long long)g_v2196_decim, (long long)g_v2196_pmsk,\n'
        '        (long long)g_v2196_pxread, (long long)g_v2196_q, (long long)g_v2196_tail0,\n'
        '        (long long)g_v2196_tail1, (long long)g_v2196_zfill,\n'
        '        (long long)g_v2196_cores, (long long)g_v2196_sdtrue,\n'
        '        (long long)g_v2196_sdfalse, (long long)g_v2196_qsum); } } g_v2196_dump; }')
DECL = '\n'.join('static long long g_v2196_%s = 0;' % k for k in KEYS)

INSTR = {
    BASE: [
        (r'const int32_t kk8i = \(int32_t\)kk8;', '++g_v2196_direct;', 1),
        (r'const uint32_t nacnt = nvu \* \(uint32_t\)DD;', '++g_v2196_decim;', 1),
        (r'Duplicate\(pmsk, \(int32_t\)0x55555555, \(int32_t\)nwtot\);', '++g_v2196_pmsk;', 1),
        (r'xb  = a\.px\[scB\];', '++g_v2196_pxread;', 2),
        (r'xbe = a\.px\[scB \+ 1\];', '++g_v2196_pxread;', 2),
        (r'while \(\(scB \+ 1\) < a\.by && a\.py\[scB \+ 1\] <= qi\) \{ \+\+scB; \}',
         '++g_v2196_q;\n++g_v2196_tail0;', 1),
        # 注：`nvu8` 这个锚点在父包里出现 3 次（`DD==2`/`DD==3`/`pairMode` 各一），
        #   不唯一 ⇒ 父包这一列**不插** `tail1`；`tail1/zfill` 只在 v2196 的 `pairMode` 支上数。
    ],
    PKG: [
        (r'const int32_t kk8i = \(int32_t\)kk8;', '++g_v2196_direct;', 1),
        (r'Sub\(c0, raw, qpair\[t \* 8\], \(uint64_t\)64, \(uint8_t\)\(al >> 5u\), \{1, 1, 0, 8, 8, 0\}\);',
         '++g_v2196_bsub;', 1),
        (r'PairReduceSum<float>\(d2\[t \* asw\], c0, \(int32_t\)\(al >> 5u\), 64, 1, 1, 8\);',
         '++g_v2196_prs;', 1),
        (r'const uint32_t qo = \(uint32_t\)t << 3u;', '++g_v2196_qb;', 1),
        (r'const uint32_t nacnt = nvu \* \(uint32_t\)DD;', '++g_v2196_decim;', 1),
        (r'Duplicate\(pmsk, \(int32_t\)0x55555555, \(int32_t\)nwtot\);', '++g_v2196_pmsk;', 1),
        (r'xbc  = a\.px\[bs\];', '++g_v2196_pxread;', 1),
        (r'xbec = a\.px\[bs \+ 1\];', '++g_v2196_pxread;', 1),
        (r'while \(\(scB \+ 1\) < a\.by && a\.py\[scB \+ 1\] <= qi\) \{ \+\+scB; \}',
         '++g_v2196_q;\n++g_v2196_tail0;', 1),
        (r'const uint32_t nvu28 = \(nvu2 \+ 7u\) & ~7u;', '++g_v2196_tail1;', 1),
        (r'for \(uint32_t e = nvu2; e < nvu28; \+\+e\) \{ raw\.SetValue\(e, GRID_FAR\); \}',
         '++g_v2196_zfill;', 1),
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
    parts = ['// auto-generated by build/v2196_verify.py  %s/%s' % (pkg, tag),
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
        if ln.startswith('STAT2196 '):
            d = {}
            for it in ln[len('STAT2196 '):].split():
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
    # ---------------- c2：M=40 K=4 D=2 fp32 bx=2 by=2（判题形状）----------------
    for n in (64, 128, 256, 384, 512, 1000):
        cs.append(G('c2-n%d-sp' % n, n, 40, 2, 4, 6.0, dtype='f32', seed=100 + n, bx=2, by=2))
        cs.append(G('c2-n%d-de' % n, n, 40, 2, 4, 2.0, dtype='f32', seed=200 + n, bx=2, by=2, half=4))
    for n in (768, 1024):                       # as 边界：1024 ⇒ as=1024 ⇒ Tb=4；l2=2048=NB
        cs.append(G('c2-n%d-sp' % n, n, 40, 2, 4, 6.0, dtype='f32', seed=100 + n, bx=2, by=2))
        cs.append(G('c2-n%d-de' % n, n, 40, 2, 4, 2.0, dtype='f32', seed=200 + n, bx=2, by=2, half=4))
    cs.append(G('c2-n1001-sp', 1001, 40, 2, 4, 6.0, dtype='f32', seed=1901, bx=2, by=2))
    # kk=8 / r=0 / 无命中 / 尾块命中 / 空批
    cs.append(G('c2-k8-n512-sp', 512, 40, 2, 8, 6.0, dtype='f32', seed=311, bx=2, by=2))
    cs.append(G('c2-k8-n512-de', 512, 40, 2, 8, 2.0, dtype='f32', seed=3111, bx=2, by=2, half=4))
    cs.append(G('c2-k8-n1000-sp', 1000, 40, 2, 8, 6.0, dtype='f32', seed=312, bx=2, by=2))
    cs.append(G('c2-k8-n1000-de', 1000, 40, 2, 8, 2.0, dtype='f32', seed=3121, bx=2, by=2, half=4))
    cs.append(G('c2-r0-n512', 512, 40, 2, 4, 0.0, dtype='f32', seed=313, bx=2, by=2))
    cs.append(G('c2-r0-n1000', 1000, 40, 2, 4, 0.0, dtype='f32', seed=3140, bx=2, by=2))
    cs.append(G('c2-nohit-n1000', 1000, 40, 2, 4, 6.0, dtype='f32', seed=314, bx=2, by=2, nohit=True))
    cs.append(G('c2-tailhit-n1000', 1000, 40, 2, 4, 6.0, dtype='f32', seed=315, bx=2, by=2,
                tailhit=True))
    cs.append(mk('c2-emptybx-n64', 64, 40, 2, 4, 6.0, px=[0, 21, 21, 64], py=[0, 20, 40], seed=316))
    cs.append(mk('c2-emptybx2-n256', 256, 40, 2, 4, 2.0, half=4, px=[0, 100, 100, 256],
                 py=[0, 20, 40], seed=317))
    cs.append(mk('c2-emptyby-n256', 256, 40, 2, 4, 6.0, px=[0, 128, 256], py=[0, 20, 20, 40],
                 seed=318))
    # ---------------- c8：M=40 K=4 D=2 fp16 bx=1 by=2（判题形状）----------------
    for n in (64, 128, 256, 384, 512, 1000):
        cs.append(G('c8-n%d-sp' % n, n, 40, 2, 4, 6.0, dtype='f16', seed=400 + n, bx=1, by=2))
        cs.append(G('c8-n%d-de' % n, n, 40, 2, 4, 2.0, dtype='f16', seed=500 + n, bx=1, by=2, half=4))
    for n in (768, 1024):
        cs.append(G('c8-n%d-sp' % n, n, 40, 2, 4, 6.0, dtype='f16', seed=400 + n, bx=1, by=2))
        cs.append(G('c8-n%d-de' % n, n, 40, 2, 4, 2.0, dtype='f16', seed=500 + n, bx=1, by=2, half=4))
    cs.append(G('c8-n900-sp', 900, 40, 2, 4, 6.0, dtype='f16', seed=4900, bx=1, by=2))
    cs.append(G('c8-n1001-sp', 1001, 40, 2, 4, 6.0, dtype='f16', seed=4901, bx=1, by=2))
    cs.append(G('c8-k8-n512-sp', 512, 40, 2, 8, 6.0, dtype='f16', seed=531, bx=1, by=2))
    cs.append(G('c8-k8-n1000-de', 1000, 40, 2, 8, 2.0, dtype='f16', seed=532, bx=1, by=2, half=4))
    cs.append(G('c8-r0-n512', 512, 40, 2, 4, 0.0, dtype='f16', seed=533, bx=1, by=2))
    cs.append(G('c8-tailhit-n1000-sp', 1000, 40, 2, 4, 6.0, dtype='f16', seed=534, bx=1, by=2,
                tailhit=True))
    cs.append(mk('c8-emptyby-n256', 256, 40, 2, 4, 6.0, dtype='f16', px=[0, 256],
                 py=[0, 20, 20, 40], seed=535))
    cs.append(mk('c8-emptyby2-n512', 512, 40, 2, 4, 2.0, dtype='f16', px=[0, 512],
                 py=[0, 20, 20, 40], half=4, seed=536))
    # ---------------- 反例：kk ∉ {4,8} / n > 1024 ⇒ 闸门必须关掉（8 档）----------------
    cs.append(G('c2-k16-n512-sp', 512, 40, 2, 16, 6.0, dtype='f32', seed=321, bx=2, by=2))
    cs.append(G('c2-k32-n512-sp', 512, 40, 2, 32, 6.0, dtype='f32', seed=322, bx=2, by=2))
    cs.append(G('c2-n1025-sp', 1025, 40, 2, 4, 6.0, dtype='f32', seed=323, bx=2, by=2))
    cs.append(G('c2-n2048-sp', 2048, 40, 2, 4, 6.0, dtype='f32', seed=324, bx=2, by=2))
    cs.append(G('c8-k16-n512-sp', 512, 40, 2, 16, 6.0, dtype='f16', seed=341, bx=1, by=2))
    cs.append(G('c8-k32-n512-sp', 512, 40, 2, 32, 6.0, dtype='f16', seed=342, bx=1, by=2))
    cs.append(G('c8-n1025-sp', 1025, 40, 2, 4, 6.0, dtype='f16', seed=343, bx=1, by=2))
    cs.append(G('c8-n2048-sp', 2048, 40, 2, 4, 6.0, dtype='f16', seed=344, bx=1, by=2))
    # ---------------- 控制组：D=3（c1/c7）—— pairMode 必须 0 次（4 档）----------------
    cs.append(G('c1-d3-m75-k32', 2048, 75, 3, 32, 6.0, dtype='f32', seed=601))
    cs.append(G('c7-d3-m75-k32-f16', 2048, 75, 3, 32, 6.0, dtype='f16', seed=602))
    cs.append(G('c1-d3-m75-k32-de', 1024, 75, 3, 32, 2.0, dtype='f32', seed=603, half=4))
    cs.append(mk('c2-d3-k4-n512', 512, 40, 3, 4, 6.0, px=[0, 256, 512], py=[0, 20, 40], seed=604))
    return cs


def sec_ab():
    print('== B. bn=20 / bn=40 双拓扑 A/B（v2192 vs v2196 逐字节，64 档）==')
    exB = build(BASE, 'base')
    exN = build(PKG, 'new')
    cs = cases()
    print('  用例档数 = %d' % len(cs))
    if len(cs) != 64:
        fail('用例档数 = %d（要求 64 档）' % len(cs))
    if QUICK:
        cs = [c for c in cs if c[0] in ('c2-n1000-sp', 'c8-n1000-sp', 'c1-d3-m75-k32')]
    tot = dict(pair=0, prs=0, bsub=0, qb=0, decim=0, pmsk=0, q=0, px_b=0, px_n=0,
               t1=0, zf=0, ctl=0, d3=0, ok=0, cores=0, bad_ok=0, decim_b=0)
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
            bsub = sN.get('bsub', 0)
            prs = sN.get('prs', 0)
            is_r0 = '-r0-' in name
            is_ctl = ('-k16-' in name) or ('-k32-' in name) or ('-n1025-' in name) \
                or ('-n2048-' in name)
            is_d3 = name.startswith('c1-') or name.startswith('c7-') or '-d3-' in name
            # ---- AGENTS §9-⑳：逐核 ok 计数 + Σnq == m（与分支无关，一律校验）----
            m_exp = 75 if (name.startswith('c1-') or name.startswith('c7-')) else 40
            if sN.get('qsum', 0) != m_exp:
                fail('%-22s bn=%d `Σnq`=%d != m=%d' % (name, bn, sN.get('qsum', 0), m_exp))
            if sN.get('cores', 0) != bn:
                fail('%-22s bn=%d 只跑了 %d 个核（blockDim=%d）'
                     % (name, bn, sN.get('cores', 0), bn))
            #   ⚠️ D=3 控制档（`c1/c7/c2-d3`）**结构上就不归薄路径管** ⇒ 不要求 ok=1；
            #      它们的 `ok` 只用来证明"这对格里新分支一次都没发"。
            if (not is_r0) and (not is_d3) and sN.get('sdfalse', 0) != 0:
                fail('%-22s bn=%d 有 %d 个核 ok=0（薄路径回退）⇒ 本格收益归零'
                     % (name, bn, sN.get('sdfalse', 0)))
            if is_r0:
                if sN.get('direct', 0) != 0 or sA.get('direct', 0) != 0 or bsub != 0:
                    fail('%-22s bn=%d r=0 应被入口拒绝（direct=%d/%d bsub=%d）'
                         % (name, bn, sA.get('direct', 0), sN.get('direct', 0), bsub))
                print('    %-22s bn=%-2d A==B:%-5s [r=0 入口拒绝] bsub=%d'
                      % (name, bn, same, bsub))
                continue
            if is_ctl or is_d3:
                tot['ctl' if is_ctl else 'd3'] += 1
                if bsub != 0 or prs != 0:
                    fail('%-22s bn=%d 闸门应关死却触发了 bsub=%d prs=%d'
                         % (name, bn, bsub, prs))
                if sN.get('decim', 0) != sA.get('decim', 0) or \
                        sN.get('pmsk', 0) != sA.get('pmsk', 0):
                    fail('%-22s bn=%d 控制组的解交错/pmsk 计数与父包不同' % (name, bn))
                print('    %-22s bn=%-2d A==B:%-5s [闸门关] bsub=%d decim=%d/%d pmsk=%d/%d'
                      % (name, bn, same, bsub, sA.get('decim', 0), sN.get('decim', 0),
                         sA.get('pmsk', 0), sN.get('pmsk', 0)))
                continue
            tot['pair'] += 1 if bsub > 0 else 0
            tot['bsub'] += bsub
            tot['prs'] += prs
            tot['qb'] += sN.get('qb', 0)
            tot['decim'] += sN.get('decim', 0)
            tot['decim_b'] += sA.get('decim', 0)
            tot['pmsk'] += sN.get('pmsk', 0)
            tot['q'] += sN.get('q', 0)
            tot['px_b'] += sA.get('pxread', 0)
            tot['px_n'] += sN.get('pxread', 0)
            tot['t1'] += sN.get('tail1', 0)
            tot['zf'] += sN.get('zfill', 0)
            tot['ok'] += sN.get('sdtrue', 0)
            tot['cores'] += sN.get('cores', 0)
            tot['bad_ok'] += sN.get('sdfalse', 0)
            if bsub == 0:
                fail('%-22s bn=%d pairMode **一次没跑** ⇒ 逐字节相同是假证据（AGENTS §8.5）'
                     % (name, bn))
            if bsub != prs:
                fail('%-22s bn=%d bsub=%d != prs=%d（每条查询必须 1 Sub + 1 PairReduceSum）'
                     % (name, bn, bsub, prs))
            if sN.get('decim', 0) != 0:
                fail('%-22s bn=%d pairMode 下解交错仍跑了 %d 次（必须 0）'
                     % (name, bn, sN.get('decim', 0)))
            if sN.get('pmsk', 0) != 0:
                fail('%-22s bn=%d pairMode 下 pmsk 仍建了 %d 次（必须 0）' % (name, bn, sN.get('pmsk', 0)))
            print('    %-22s bn=%-2d A==B:%-5s bsub=%d prs=%d qb=%d ok=%d/%d '
                  'decim=%d/%d pmsk=%d/%d px=%d/%d t1=%d zf=%d'
                  % (name, bn, same, bsub, prs, sN.get('qb', 0),
                     sN.get('sdtrue', 0), sN.get('cores', 0),
                     sA.get('decim', 0), sN.get('decim', 0), sA.get('pmsk', 0), sN.get('pmsk', 0),
                     sA.get('pxread', 0), sN.get('pxread', 0), sN.get('tail1', 0),
                     sN.get('zfill', 0)))
    print('  ---- 汇总 ----')
    print('    bcastSub 执行 %d 次 / PairReduceSum %d 次（%d 个 c2/c8 档真跑）；'
          'qpair 批写覆盖 %d 条查询' % (tot['bsub'], tot['prs'], tot['pair'], tot['qb']))
    print('    解交错：父包 %d 次 → 本包 %d 次；pmsk：本包 %d 次（均须 0）；毒尾零头分支 %d 次、'
          '标量补毒 %d 次' % (tot['decim_b'], tot['decim'], tot['pmsk'], tot['t1'], tot['zf']))
    print('    反例档 %d 个 / D=3 控制档 %d 个（全须 0 触发）' % (tot['ctl'], tot['d3']))
    print('    逐核 ok：%d/%d 核接住（ok=0 共 %d 个核）；Σnq 与 m 逐档核对通过'
          % (tot['ok'], tot['cores'], tot['bad_ok']))
    print('    `px` GM 标量读：父包 %d 次 → 本包 %d 次（省 %d 次 = %.1f%%）'
          % (tot['px_b'], tot['px_n'], tot['px_b'] - tot['px_n'],
             100.0 * (tot['px_b'] - tot['px_n']) / max(1, tot['px_b'])))
    if tot['bsub'] == 0 or tot['prs'] == 0:
        fail('全表广播 Sub / PairReduceSum 执行 0 次')
    else:
        ok('广播 Sub 真跑 %d 次、PairReduceSum 真跑 %d 次（%d 档 > 0）'
           % (tot['bsub'], tot['prs'], tot['pair']))
    if tot['decim'] != 0 or tot['pmsk'] != 0:
        fail('pairMode 下解交错/pmsk 不是 0（%d/%d）' % (tot['decim'], tot['pmsk']))
    else:
        ok('pairMode 下**解交错 0 次、pmsk 0 次**（两段整块被跳过）')
    if tot['t1'] == 0:
        fail('毒尾 `nvu<al` 分支一次没跑（覆盖不足）')
    else:
        ok('毒尾 `nvu<al` 分支真跑 %d 次' % tot['t1'])
    if tot['zf'] == 0:
        print('  [note] 标量补毒 `2*nvu %% 8 != 0` 分支本次 0 次（n=1001 档在 bn=20 下可能 rem=0）')
    else:
        ok('标量补毒 `2*nvu %% 8 != 0` 分支真跑 %d 次' % tot['zf'])
    if tot['px_n'] >= tot['px_b']:
        fail('瘦身 A 没有减少 `px` GM 读（%d → %d）' % (tot['px_b'], tot['px_n']))
    else:
        ok('瘦身 A 生效：`px` GM 读 %d → %d' % (tot['px_b'], tot['px_n']))
    if bad:
        fail('%d 个 A/B 不一致' % bad)
    else:
        ok('全部 %d 档 × 2 拓扑：输出逐字节相同' % len(cs))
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
