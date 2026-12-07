# -*- coding: utf-8 -*-
"""[v2142-c4-break] 包定向验证（父包 = v2136-c2-thin-unlock）。

唯一变量：把 `ignore_same_index` 的自命中剔除从
  **旧**：阶段 5 距离域的 6 条 `w = nb*as` 宽向量惩罚链
        （`Adds(-qi)` / `Mul` / `Mins 1` / `Adds -1` / `Muls -1e30` / `Add(dB,dB,tB)`）
  **新**：`CompareScalar<LE>` 得到命中掩码之后，逐查询再做一条
        `CompareScalar<NE>(msk2, ppj, qi, al)` + `And(msk, msk, msk2, al/32)`（掩码清位）
两者**逐位等价**（都是「j == qi ⇒ 该位清掉」），但新路只花 `al` lane 的一次比较 + `al/32` 字的一次位与，
而旧路花 5 条 `w` 宽 op（c4 的 `as > al`，实测 `as≈768 / al≈704` ⇒ 5×768 lane/查询）。

装置（全部只 import，不改任何冻结文件）：
  · `build/v2134_verify.py` —— `ab`（SIM 抽取/shim/29 用例矩阵/run）、`ch`（40 线程驱动 + SORT_STUB）
  · `build/v2098_us4/shim2098.h` / `build/research/2dtile/shim2dt.h` —— 内核 TU 的 AscendC 桩
本脚本自己实现 §0 静态红线+身份 / §1 UB 台账 / §2 判题拓扑 bn=40 稠密矩阵（B vs P 逐字节）/ §3 29×2 回归。

本机 shim 没有位与原语 ⇒ TU 里定义 `V2142_SHIM`，把 `And(mw, mw, mw2, nw)` 换成逐字复刻（见图注）。
⚠️ 门禁盲点：**`And<int32_t>` 这条原语本机既编不过也测不到**；本机只证「掩码清位」的语义。
⚠️ 本机无 NPU ⇒ 全部是语义与门控证据；任何 µs/收益数字必须标 `[UNVERIFIED]`。

用法：
  python -X utf8 -B build/v2142_verify.py            # 全跑
  python -X utf8 -B build/v2142_verify.py --only 0   # 只跑静态段
  python -X utf8 -B build/v2142_verify.py --quick    # 跳过 §3 的 29 用例回归
"""
import hashlib
import importlib.util
import io
import os
import re
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
PKG = 'v2142-c4-break'
PARENT = 'v2136-c2-thin-unlock'
PKGDIR = os.path.join(ROOT, 'ops', 'radius', PKG)
PARDIR = os.path.join(ROOT, 'ops', 'radius', PARENT)
KERNEL = os.path.join(PKGDIR, 'op_kernel', 'radius.cpp')
KERNEL_P = os.path.join(PARDIR, 'op_kernel', 'radius.cpp')
HOST = os.path.join(PKGDIR, 'op_host', 'radius.cpp')
OUTD = os.path.join(ROOT, 'build', 'v2142_verify_out')
os.makedirs(OUTD, exist_ok=True)

_spec = importlib.util.spec_from_file_location('v2134v', os.path.join(ROOT, 'build', 'v2134_verify.py'))
V = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(V)
V.PKG = PKG
V.PARENT = PARENT
V.KERNEL = KERNEL
V.HOST = HOST
V.OUTD = OUTD
ab, ch = V.ab, V.ch
FAILS = V.FAILS


def fail(msg):
    FAILS.append(msg)
    print('  FAIL ' + msg)


def read_txt(p):
    return io.open(p, encoding='utf-8').read()


FILES = ['op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
         'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']


# ==================================================== §0 静态红线 + 身份
def part0_static():
    print('\n=== 0) 静态红线 / 四文件身份 / 唯一变量锚点 ===')
    tot = 0
    for rel in FILES:
        a = os.path.join(PKGDIR, rel)
        b = os.path.join(PARDIR, rel)
        da = open(a, 'rb').read()
        db = open(b, 'rb').read()
        tot += len(da)
        crlf = da.count(b'\r\n')
        cr = da.count(b'\r')
        same = 'IDENTICAL' if da == db else 'CHANGED'
        print('  %-30s %7d B  %-9s CRLF=%d CR=%d  md5=%s'
              % (rel, len(da), same, crlf, cr, hashlib.md5(da).hexdigest()[:12]))
        if crlf or cr:
            fail('0 %s 有 CR（CRLF=%d CR=%d）' % (rel, crlf, cr))
        if len(da) >= 390000:
            fail('0 %s 超过 390 KB' % rel)
        if rel != 'op_kernel/radius.cpp' and da != db:
            fail('0 %s 与父包不是逐字节相同（本包只许改 kernel）' % rel)
    print('  四文件合计 %d B (%.1f KB) < 390000 B' % (tot, tot / 1024.0))
    if tot >= 390000:
        fail('0 四文件合计超 390 KB')

    t = read_txt(KERNEL).replace('\r\n', '\n')
    o = read_txt(KERNEL_P).replace('\r\n', '\n')
    # 禁止形态（只查**新增**，父包既存由父包自己的门禁负责）
    for tag, pat in (('PRINTF', r'\bPRINTF'), ('getenv', r'\bgetenv'),
                     ('Muls<int32_t>', r'Muls<int32_t>'), ('Duplicate<int64_t>', r'Duplicate<int64_t>'),
                     ('CAST_FLOOR', r'CAST_FLOOR'), ('Select(', r'(?<![A-Za-z_])Select\('),
                     ('workspace!=0', r'GetWorkspaceSizes\(1\)\[0\]\s*=\s*[1-9]')):
        n = len(re.findall(pat, t))
        m = len(re.findall(pat, o))
        state = 'ok' if n <= m else 'BAD'
        print('  %-18s 本包 %d / 父包 %d  %s' % (tag, n, m, state))
        if n > m:
            fail('0 新增禁止形态 %s' % tag)
    # AICore 禁 unsigned <-> float：只查新增行
    of = set(o.split('\n'))
    new_lines = [l for l in t.split('\n') if l not in of]
    bad = [l for l in new_lines
           if re.search(r'\((float|double)\)\s*\(\s*(uint|unsigned|size_t)', l)]
    print('  新增行 %d 条，其中 unsigned->float 强转 %d 条' % (len(new_lines), len(bad)))
    if bad:
        fail('0 新增行含 unsigned->float: %s' % bad[:2])
    # noinline / 同步数量不许减
    for tag, pat in (('noinline', 'noinline'), ('SyncAll', r'\bSyncAll\s*\(')):
        a2 = len(re.findall(pat, t))
        b2 = len(re.findall(pat, o))
        print('  %-10s 本包 %d / 父包 %d  %s' % (tag, a2, b2, 'ok' if a2 == b2 else 'BAD'))
        if a2 != b2:
            fail('0 %s 数量变化（本包不动同步/内联结构）' % tag)
    # ---- 唯一变量锚点 ----
    anchors = [('constexpr int oM2', 1), ('msk2 {', 1), ('CMPMODE::NE', 1),
               ('And(mw16, mw16, mw2_16, (int32_t)(w / 16))', 1),
               ('ReinterpretCast<uint16_t>', 2), ('#ifdef V2142_SHIM', 1)]
    for k, need_n in anchors:
        c = t.count(k)
        print('  锚点 %-46s %d (>=%d)' % (k, c, need_n))
        if c < need_n:
            fail('0 机制锚点缺失 %s' % k)
    # ---- `And` 的数据类型红线（官方 atlasascendc_api_07_0041.html）----
    #   Atlas A2/A3 上 `And` 只保证 int16_t / uint16_t；`int32_t` 走 count 版时 count 要写 2 倍才准
    #   （Atlas 训练/推理系列直接编译报错）⇒ 必须 `ReinterpretCast<uint16_t>` 后再调。
    #   只查 `And(` 自己的行：父包别处用 `ReinterpretCast<int32_t>` 做**标量**位扫描（L5220 一带）是合法的。
    and_lines = [l for l in t.split('\n') if re.search(r'(?<![A-Za-z_])And\(', l)]
    bad_and = [l.strip() for l in and_lines if 'int32_t>' in l or 'int16_t>' in l]
    print('  And 调用 %d 条，其中带 int32_t>/int16_t> 模板实参的 %d 条（应 0）'
          % (len(and_lines), len(bad_and)))
    if bad_and:
        fail('0 And 用了 int32_t 形态：%s' % bad_and[:2])
    for bad in ('And(mw[', '(int32_t)nw)'):
        c = t.count(bad)
        print('  And 类型红线 %-24s %d (应 0)' % (bad, c))
        if c:
            fail('0 And 用了 int32_t 形态：%s' % bad)
    # `And` 的 dst/src 必须是同一 uint16_t 类型，且 count 用 `w/16`（元素数，不是字节数、不是 w）
    for must in ('And(mw16, mw16, mw2_16, (int32_t)(w / 16))',):
        if t.count(must) != 1:
            fail('0 And 调用形态不对：%s' % must)
    # 旧惩罚链必须**恰好删掉 1 处**（`spOK` 臂那一份；`non-spOK/qsArm` 臂的那份原样保留，它走标量分支）
    for k in ('-1.0e30f', 'Mins(tB, tB, 1.0f', 'Muls(tB, tB, -1.0e30f'):
        c = t.count(k)
        c0 = o.count(k)
        print('  旧链清除 %-22s 本包 %d / 父包 %d (应 −1)' % (k, c, c0))
        if c0 - c != 1:
            fail('0 旧惩罚链删除数量不对 %s（本包 %d / 父包 %d）' % (k, c, c0))
    if t.count('Adds(tB[ts * as], u.ppj, -(float)(int32_t)qi2, al)') != 0:
        fail('0 旧链的 Adds 分片还在')
    # UB 断言：本包峰值 = 父包 188928 + 512 B 第二掩码
    for pat, txt in ((r'RadiusCsrUB<2>::ubEnd == 189440', '本包 DD==2 峰 189440'),
                     (r'RadiusCsrUB<2>::oM2 == 188928', '本包 msk2 落点 188928')):
        ok = len(re.findall(pat, t)) >= 1
        print('  UB 断言 %-28s %s' % (txt, 'ok' if ok else 'MISSING'))
        if not ok:
            fail('0 UB 断言缺失：%s' % txt)


# ==================================================== §1 UB 台账
def part1_ub():
    print('\n=== 1) UB 台账（解析式重算 vs 源内 static_assert）===')
    UB = 192512
    for dd in (2, 3):
        ccap = 1280 if dd == 2 else 1736
        pcap = 4096 if dd == 2 else 2048
        nmax = 1024 if dd == 2 else 1728
        spcap = 2 * nmax
        qblk, pblk, mskB = 128, 512, 512
        oPX = 9 * ccap * 4
        oTM = oPX + pcap * 4 * 4 + pcap * 4          # PX PY PZ PJ DD TM
        oMK = oTM + pcap * 4
        oHT = oMK + mskB
        oQC = oHT + pcap * 4
        oQI = oQC + 3 * qblk * 4
        oRW = oQI + qblk * 4
        oHV = oRW + 3 * pblk * 4
        oR3 = oHV + 3 * pblk * 2
        oSR = oR3 + 2048 * 4
        oOF = oSR + nmax * 4
        oSA = oOF + nmax * 4
        oSB = oSA + spcap * 4
        oM2 = 188928 if dd == 2 else (oSB + spcap * 4)
        ubEnd = oM2 + mskB
        free = UB - ubEnd
        print('  DD=%d  oPX=%d oHT=%d oHV=%d oR3=%d oRW=%d oM2=%d ubEnd=%d 余 %d B (%.1f KiB)'
              % (dd, oPX, oHT, oHV, oR3, oRW, oM2, ubEnd, free, free / 1024.0))
        if dd == 2 and (ubEnd != 189440 or oM2 != 188928):
            fail('1 DD==2 台账与源内断言不一致（ubEnd=%d oM2=%d）' % (ubEnd, oM2))
        if oM2 % 32:
            fail('1 DD=%d msk2 落点 %d 非 32 B 对齐' % (dd, oM2))
        if ubEnd > UB:
            fail('1 DD=%d UB 越界 %d > %d' % (dd, ubEnd, UB))
        if free < 512:
            fail('1 DD=%d 余量 %d < 512 B（掩码批最坏写满）' % (dd, free))
        # 掩码批最坏写：批内 w = nb*as ≤ pcap 位 ⇒ w/8 ≤ pcap/8 字节，必须装得进 mskB
        if pcap // 8 > mskB:
            fail('1 DD=%d pcap/8=%d > mskB=%d（掩码批会越界）' % (dd, pcap // 8, mskB))
        # `And<uint16_t>` 的 count = w/16 个元素 ⇒ 最坏 pcap/16 个 uint16，必须 ≤ mskB/2
        if pcap // 16 > mskB // 2:
            fail('1 DD=%d And 的 count 最坏 %d 个 uint16 > 缓冲 %d（越界）'
                 % (dd, pcap // 16, mskB // 2))
        # 32 B 粒度：w 是 256 的倍数 ⇒ w/8 字节恒为 32 的整数倍（`And` 写长按 32 B 落盘）
        for nbv in (1, 2, 3, 4, 5, 8):
            wv = nbv * 256
            if (wv // 8) % 32:
                fail('1 DD=%d nb=%d 的 w/8=%d 不是 32 的整数倍' % (dd, nbv, wv // 8))


# ==================================================== §1b 解析账（c4 vs c5）
def part1b_model():
    print('\n=== 1b) 解析账：c4 为什么比 c5 慢 2.16×（[UNVERIFIED]，模型非真机）===')
    # 判题形状（FACTS.md §66）：c4 D=2 f32 n∈[16384,20480] m>=12288 k=32 ignSame=1
    #                        c5 D=3 f16 n∈[57344,65536] m≈4095 k=32 ignSame=0
    rows = [
        # name, n, m, d, al64(mode), as, k, kk8, ignSame, spOK, qsArm
        ('c4', 20480, 22272, 2, 704, 768, 32, 32, 1, 1, 0),
        ('c5', 61440,  4095, 3, 960, 1024, 32, 32, 0, 1, 1),
    ]
    print('  %-3s %-6s %-6s %-3s %-5s %-5s %-8s %-6s %-7s %-9s'
          % ('格', 'n', 'm', 'DD', 'al64', 'as', '查询/核', 'nb', 'w', 'lane/查询'))
    lane = {}
    for (nm, n, m, d, al, asc, k, kk8, ign, spok, qs) in rows:
        nq = int(round(m / 40.0))
        nb = min(4096 // asc if asc else 1, 16)
        w = nb * asc
        # 阶段 5 的 lane 账，**摊到 1 条查询**（批内一条 op 覆盖 nb 条查询 ⇒ 除以 nb）
        if d == 2:
            dist = 2 * al + 3 * asc            # Adds(ppx) al + Mul as + Adds(ppy) al + Mul as + Add as
        else:
            dist = 3 * al + 5 * asc            # 三轴各一次 Adds(al) + Mul(as)，再两次 Add(as)
        ign_cost = (al + 5 * asc) if ign else 0     # Adds(tB, ppj, -qi) al ×nb/nb + 5 条 w 宽 /nb
        misc = asc + asc + al + 2 * kk8 // nb       # CompareScalar(w)/nb + Duplicate(dd)(w)/nb + GatherMask(al) + Cast/Dup
        stage6 = 416
        lane[nm] = dist + ign_cost + misc + stage6
        print('  %-3s %-6d %-6d %-3d %-5d %-5d %-8d %-6d %-7d %-9d'
              % (nm, n, m, d, al, asc, nq, nb, w, lane[nm]))
    nq4, nq5 = 22272 / 40.0, 4095 / 40.0
    print('  查询数之比      m(c4)/m(c5) = %.2f  （%.0f vs %.0f 条/核）' % (22272 / 4095.0, nq4, nq5))
    print('  输出字节之比    2*m*k*8      = %.2f  （%.1f MB vs %.1f MB）'
          % (22272 / 4095.0, 2 * 22272 * 32 * 8 / 1e6, 2 * 4095 * 32 * 8 / 1e6))
    print('  单查询 lane 之比 c4/c5       = %.2f' % (lane['c4'] / float(lane['c5'])))
    price = 419.4e-6 * 1.8e9 / nq4 / lane['c4']
    print('  有效价 = %.4f cycle/lane（cycle/查询 %.0f ÷ lane/查询 %d）'
          % (price, 419.4e-6 * 1.8e9 / nq4, lane['c4']))
    print('  ⇒ 总 lane 之比 ≈ %.2f ⇒ **c4 慢在"查询条数 × 输出条数"，不在单查询算术**'
          % (lane['c4'] * nq4 / (lane['c5'] * nq5)))
    old_l = 704 + 5 * 768
    new_l = 704 + 3840 // 32
    print('  ⇒ 本包只砍 c4 独有的 `ignSame` 惩罚链：旧 %d lane/查询（%.1f%%）→ 新 %d ⇒ 省 %d'
          % (old_l, 100.0 * old_l / lane['c4'], new_l, old_l - new_l))
    print('    按 %.4f cycle/lane 反解 ⇒ 省 ≈ %.0f cycle/查询，净 ≈ %.0f'
          % (price, (old_l - new_l) * price, (old_l - new_l) * price))
    print('    ⇒ 预期 419.4 → **≈ %.0f µs（%.2f×）[UNVERIFIED]**'
          % (419.4 * (1.0 - (old_l - new_l) * price / (419.4e-6 * 1.8e9 / nq4)),
             1.0 / (1.0 - (old_l - new_l) * price / (419.4e-6 * 1.8e9 / nq4))))


# ==================================================== 编译装置
def compose(tag, vec, kern):
    """本包自己的 TU 组合：额外 `#define V2142_SHIM 1`（父包/变异体上无害）。"""
    shim = read_txt(os.path.join(ROOT, 'build', 'v2098_us4', 'shim2098.h'))
    if vec:
        for pat in ('static unsigned char g_vec_ub', 'static long long g_n_', 'static long g_wrm'):
            shim = shim.replace(pat, 'static thread_local ' + pat[len('static '):])
        shim += ch.SORT_STUB
    core = ab.SIM.extract_core(kern)
    parts = [
        '// auto-gen v2142_verify %s' % tag,
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链',
        '#define V2142_SHIM 1',
        '#define RADIUS_PROBE 1' if vec else '',
        core, ch.DRV,
    ]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        fail('编译 %s 失败' % tag)
        return None
    print('  编译 OK: %s' % os.path.basename(exe))
    return exe


# ==================================================== §2 bn=40 判题拓扑稠密矩阵
NS = [16384, 20000, 24000]
MS = [4096, 8192, 16384, 24000]
KS = [64, 128]
# 三条臂：(d, f16, ign, same) —— X 打新分支；Y/Z 是"新分支不许跑"的对照
ARMS = [
    ('X-ign1', 2, 0, 1, 0),
    ('Y-ign0', 2, 0, 0, 0),
    ('Z-d3f16', 3, 1, 0, 0),
]


def csr_parse(stdout):
    line = ''
    for ln in (stdout or '').splitlines():
        if ln.startswith('CSR '):
            line = ln
    d = {'ok': -1, 'unwritten0': -1, 'unwritten1': -1, 'viol': -1, 'nqsum': -1}
    for tok in line.split():
        for k in d:
            if tok.startswith(k + '='):
                try:
                    d[k] = int(tok.split('=')[1])
                except ValueError:
                    pass
    return d


def run_one(exe, n, m, d, k, r, f16, ign, same, hot, tag, bn):
    out = os.path.join(OUTD, 'm.%s.n%d.m%d.d%d.k%d.r%d.bn%d.bin' % (tag, n, m, d, k, int(r * 1000), bn))
    args = [str(n), str(m), str(d), str(k), '%.6f' % r, str(f16), str(ign), str(same), str(hot)]
    p = subprocess.run([exe, out] + args, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    if p.returncode != 0:
        return None, None, (p.stderr or '').strip()[-300:]
    return open(out, 'rb').read(), csr_parse(p.stdout), ''


def part2_dense():
    print('\n=== 2) 判题拓扑 bn=40 稠密矩阵：本包(B) vs 父包(P) 逐字节；变异体(M) 证新分支真执行 ===')
    print('  形状 n∈%s × m∈%s × k∈%s，r=0.13，臂 %s' % (NS, MS, KS, [a[0] for a in ARMS]))
    srcB = read_txt(KERNEL)
    mut = srcB.replace('CMPMODE::NE, (uint32_t)al', 'CMPMODE::EQ, (uint32_t)al')
    nmut = srcB.count('CMPMODE::NE, (uint32_t)al')
    if nmut != 1:
        fail('2 变异点应恰 1 处，实为 %d 处' % nmut)
    print('  变异点：`CMPMODE::NE` → `CMPMODE::EQ`（%d 处）⇒ 掩码只留自命中，任何跑过新分支的形状必不一致' % nmut)
    exB = compose('B', True, KERNEL)
    exP = compose('P', True, KERNEL_P)
    mpath = os.path.join(OUTD, '_kern_M.cpp')
    with io.open(mpath, 'w', encoding='utf-8', newline='\n') as f:
        f.write(mut)
    exM = compose('M', True, mpath)
    if not (exB and exP and exM):
        return
    npass = nfail = nfire = 0
    for arm, d, f16, ign, same in ARMS:
        for n in NS:
            for m in MS:
                for k in KS:
                    r = 0.13
                    tagn = '%s' % arm
                    bB, cB, eB = run_one(exB, n, m, d, k, r, f16, ign, same, 0, 'B', 40)
                    bP, cP, eP = run_one(exP, n, m, d, k, r, f16, ign, same, 0, 'P', 40)
                    line = '  %-8s n=%-6d m=%-6d d=%d f16=%d k=%-3d' % (arm, n, m, d, f16, k)
                    ok = True
                    if bB is None or bP is None:
                        fail('2 %s n=%d m=%d k=%d 运行失败 %s|%s' % (arm, n, m, k, eB, eP))
                        print(line + ' CRASH')
                        nfail += 1
                        continue
                    eq = (bB == bP)
                    if not eq:
                        lim = min(len(bB), len(bP))
                        p0 = next((t for t in range(lim) if bB[t] != bP[t]), lim)
                        line += ' B!=P@%d' % p0
                        ok = False
                    # ok 计数：X 臂要求全部核一致（要么 40 要么 0，不许混合）
                    if cB['ok'] not in (0, 40):
                        line += ' okMIX=%d' % cB['ok']
                        ok = False
                    if cB['unwritten0'] not in (0,) or cB['unwritten1'] not in (0,):
                        line += ' unw=%d/%d' % (cB['unwritten0'], cB['unwritten1'])
                        ok = False
                    if cB['viol'] not in (0,):
                        line += ' viol=%d' % cB['viol']
                        ok = False
                    if cB['nqsum'] != m:
                        line += ' nq=%d!=%d' % (cB['nqsum'], m)
                        ok = False
                    # 变异体：X 臂（ignSame 真跑）必须不一致；Y/Z 臂必须一致（新分支不许跑）
                    bM, cM, eM = run_one(exM, n, m, d, k, r, f16, ign, same, 0, 'M', 40)
                    if bM is None:
                        fail('2M %s n=%d m=%d k=%d 运行失败 %s' % (arm, n, m, k, eM))
                        ok = False
                    else:
                        fired = (bM != bB)
                        if arm == 'X-ign1':
                            if not fired:
                                line += ' M-未见火'
                                ok = False
                            else:
                                nfire += 1
                        else:
                            if fired:
                                line += ' M-误火(该臂无 ignSame)'
                                ok = False
                    line += ' ok=%d/40 %s' % (cB['ok'], 'PASS' if ok else 'FAIL')
                    if not ok:
                        nfail += 1
                        fail('2 %s' % line.strip())
                    else:
                        npass += 1
                    print(line)
    tot = len(ARMS) * len(NS) * len(MS) * len(KS)
    print('  bn=40 稠密矩阵：%d 例，PASS %d / FAIL %d；变异体在 X 臂 %d/%d 例见火'
          % (tot, npass, nfail, nfire, len(NS) * len(MS) * len(KS)))
    if nfail:
        fail('2 稠密矩阵 %d 例不通过' % nfail)
    if nfire != len(NS) * len(MS) * len(KS):
        fail('2 变异体只在 %d/%d 个 X 臂形状见火 ⇒ 新分支覆盖不全'
             % (nfire, len(NS) * len(MS) * len(KS)))


# ==================================================== §3 29 用例 × bn{1,40} 三向回归
def part3_suite():
    print('\n=== 3) 29 用例 × bn∈{1,40}：本包标量臂(A) / 本包向量臂(B) / 父包向量臂(P) ===')
    shim2 = read_txt(ab.SHIM)
    drv = read_txt(ab.DRV)
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)

    def compose3(vec, tag, kern):
        sh = shim2
        if vec:
            for pat in ('static unsigned char g_vec_ub', 'static long long g_n_', 'static long g_wrm'):
                sh = sh.replace(pat, 'static thread_local ' + pat[len('static '):])
            sh += ch.SORT_STUB
        core = ab.SIM.extract_core(kern)
        coreB = core.replace('HardEvent::MTE2_S', 'HardEvent::MTE2_V')
        parts = [
            '// auto-gen v2142_verify part3 %s' % tag,
            ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
            sh,
            'using namespace AscendC;',
            '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链',
            '#define V2142_SHIM 1',
            coreB if vec else core, drv,
        ]
        tu = os.path.join(OUTD, '_tu_suite_%s.cpp' % tag)
        with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
            f.write('\n'.join(parts))
        exe = os.path.join(OUTD, '_suite_%s.exe' % tag)
        p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                           capture_output=True, text=True, encoding='utf-8', errors='replace')
        if p.returncode != 0:
            sys.stderr.write((p.stdout or '') + (p.stderr or ''))
            fail('3 编译 %s 失败' % tag)
            return None
        print('  编译 OK: %s' % os.path.basename(exe))
        return exe

    exA = compose3(False, 'A', KERNEL)
    exB = compose3(True, 'B', KERNEL)
    exP = compose3(True, 'P', KERNEL_P)
    if not (exA and exB and exP):
        return
    npass = nfail = 0
    for (name, n, m, d, k, r, dt, ign, same, half) in V.MATRIX:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                            same=same, half=half)
        line = '  %-22s ' % name
        case_ok = True
        for bn in (1, 40):
            oA = os.path.join(OUTD, 'suite.%s.bn%d.A.bin' % (name, bn))
            oB = os.path.join(OUTD, 'suite.%s.bn%d.B.bin' % (name, bn))
            oP = os.path.join(OUTD, 'suite.%s.bn%d.P.bin' % (name, bn))
            rA, eA = ab.run(exA, c, oA, bn)
            rB, eB = ab.run(exB, c, oB, bn)
            rP, eP = ab.run(exP, c, oP, bn)
            if rA is None or rB is None or rP is None:
                fail('3 %s bn=%d 运行失败 A=%s B=%s P=%s'
                     % (name, bn, (eA or '')[-120:], (eB or '')[-120:], (eP or '')[-120:]))
                line += ' bn%d=CRASH' % bn
                case_ok = False
                continue
            eqAB = (rA == rB)
            eqBP = (rB == rP)
            tail = ''
            if not eqAB:
                lim = min(len(rA), len(rB))
                p0 = next((t for t in range(lim) if rA[t] != rB[t]), lim)
                tail += ' A!=B@%d' % p0
                case_ok = False
            if not eqBP:
                lim = min(len(rB), len(rP))
                p0 = next((t for t in range(lim) if rB[t] != rP[t]), lim)
                tail += ' B!=P@%d' % p0
                case_ok = False
            line += ' bn%d[A==B:%s B==P:%s%s]' % (bn, eqAB, eqBP, tail)
        if case_ok:
            npass += 1
        else:
            nfail += 1
            fail('3 %s 三向不一致' % name)
        print(line)
    print('  %d 用例 × 2 档（bn=1 / bn=40）= %d 次三向逐字节对拍：PASS %d / FAIL %d'
          % (len(V.MATRIX), 2 * len(V.MATRIX), 2 * npass, 2 * nfail))


def main():
    want = set([0, 1, 15, 2, 3])
    if '--only' in sys.argv:
        i = sys.argv.index('--only')
        want = set(int(x) for x in sys.argv[i + 1].split(','))
    if '--quick' in sys.argv:
        want.discard(3)
    if 0 in want:
        part0_static()
    if 1 in want:
        part1_ub()
    if 15 in want:
        part1b_model()
    if 2 in want:
        part2_dense()
    if 3 in want:
        part3_suite()
    print('\n=== SUMMARY ===')
    if FAILS:
        print('RESULT: FAIL (%d)' % len(FAILS))
        for f in FAILS[:30]:
            print('   - ' + f)
        sys.exit(1)
    print('RESULT: PASS（四文件身份 / 静态红线 / UB 台账 / bn=40 稠密矩阵 B==P + 变异体见火 / 29×2 三向）')


if __name__ == '__main__':
    main()
