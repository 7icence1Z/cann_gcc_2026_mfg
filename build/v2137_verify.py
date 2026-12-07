# -*- coding: utf-8 -*-
"""[v2137-c4c5-routea] 包定向验证（父包 = v2125-us4-c8unlock-div32）。

本包 = **Route A 的第一腿**：DD==3 档把 `cTot` 表用恒等式 `cTot[c] == cOff[c+1] - cOff[c]` 取代、
把只写不读的 `qTot` 表删掉，ccap 表 9 → 7（释放 13888 B UB），并把池装填的每格 UB 标量读从 36 次降到 18 次。
DD==2 档**逐字节不变**（8 条 static_assert 钉死它的全部偏移，TU 能编过 = 编译期证明）。

本脚本**复用 `build/v2134_verify.py` 的整套装置**（只 import，不改它一个字节）：
  · `V.part3_matrix`     —— `_suite_vec` 29 用例 × bn∈{1,40} = **58/58** 逐字节对拍
  · `V.compile_tu`       —— 把内核核心段 + shim + 真同步 40 线程驱动拼成一个 TU
  · `ch.DRV`             —— 40 线程 `RadiusGlobalCSR` 驱动（`build/v2120_verify_fp16/_run_v2120_child.py`）
本脚本自己实现：§0 门控 / §2 CSR 矩阵（含 int16 溢出守卫档）/ §4 过采样与阶段工作量 A/B（vs 父包）/ §5 UB 台账。

⚠️ 本机无 NPU ⇒ 本脚本给的全部是**语义与门控**证据 + **装置级计数**（Σ池 lane、run 数），
   不是性能证据；任何 µs/收益数字必须标 `[UNVERIFIED]`。

用法：
  python -X utf8 -B build/v2137_verify.py            # 全跑
  python -X utf8 -B build/v2137_verify.py --only 0,5 # 只跑指定段（便宜的先跑）
"""
import hashlib
import importlib.util
import io
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
PKG = 'v2137-c4c5-routea'
PARENT = 'v2125-us4-c8unlock-div32'

PKGDIR = os.path.join(ROOT, 'ops', 'radius', PKG)
PARDIR = os.path.join(ROOT, 'ops', 'radius', PARENT)
KERNEL = os.path.join(PKGDIR, 'op_kernel', 'radius.cpp')
PART_KERNEL = os.path.join(PARDIR, 'op_kernel', 'radius.cpp')
OUTD = os.path.join(ROOT, 'build', 'v2137_verify_out')
os.makedirs(OUTD, exist_ok=True)

# ---- 复用 v2134 的装置（只读 import）----
_spec = importlib.util.spec_from_file_location('v2134v', os.path.join(ROOT, 'build', 'v2134_verify.py'))
V = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(V)
V.PKG = PKG
V.PARENT = PARENT
V.KERNEL = KERNEL
V.HOST = os.path.join(PKGDIR, 'op_host', 'radius.cpp')
V.OUTD = OUTD
ab, ch = V.ab, V.ch
FAILS = V.FAILS            # 与 v2134 共用同一个失败表（V.fail 会往里写）


def fail(msg):
    FAILS.append(msg)
    print('  FAIL ' + msg)


def read_txt(p):
    return io.open(p, encoding='utf-8').read()


def squash(s):
    return ''.join(s.split())


def strip_comments(t):
    return V.strip_comments(t)


def run(exe, args, out):
    p = subprocess.run([exe, out] + [str(a) for a in args],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    return p


# ============================================================ §5 UB 台账（纯算术，独立于编译器）
def ub_ledger(dd):
    """把 `RadiusCsrUB<DD>` 的 constexpr 选址规则**在 Python 里重算一遍**（逐字节台账）。"""
    ccap = 1280 if dd == 2 else 1736
    pcap = 4096 if dd == 2 else 2048
    nmax = 1024 if dd == 2 else 1728
    spcap = 2 * nmax
    qblk, pblk, mskB = 128, 512, 512
    ntab = 9 if dd == 2 else 7
    d = {'ntab': ntab, 'ccap': ccap, 'pcap': pcap, 'nmax': nmax, 'spcap': spcap}
    d['oPX'] = ntab * ccap * 4
    d['oPY'] = d['oPX'] + pcap * 4
    d['oPZ'] = d['oPY'] + pcap * 4
    d['oPJ'] = d['oPZ'] + pcap * 4
    d['oDD'] = d['oPJ'] + pcap * 4
    d['oTM'] = d['oDD'] + pcap * 4
    d['oMK'] = d['oTM'] + pcap * 4
    d['oHT'] = d['oMK'] + mskB
    d['oQC'] = d['oHT'] + pcap * 4
    d['oQI'] = d['oQC'] + 3 * qblk * 4
    d['oRW'] = d['oQI'] + qblk * 4
    d['oHV'] = d['oRW'] + 3 * pblk * 4
    d['oR3'] = d['oHV'] + 3 * pblk * 2
    d['oSR'] = d['oR3'] + 2048 * 4
    d['oOF'] = d['oSR'] + nmax * 4
    d['oSA'] = d['oOF'] + nmax * 4
    d['oSB'] = d['oSA'] + spcap * 4
    d['ubEnd'] = d['oSB'] + spcap * 4
    if dd == 2:                       # 父包 DD==2 的三处别名（v2043 至今未变）
        d['srampOff'], d['off8Off'] = 5120, 20480
        d['spAOff'], d['spBOff'] = 180736, 30720
        d['ubEnd'] = 188928
    else:
        d['srampOff'], d['off8Off'] = d['oSR'], d['oOF']
        d['spAOff'], d['spBOff'] = d['oSA'], d['oSB']
    return d


UB_CAP = 192512                      # 188 KiB


def g_ladder():
    """格数 G 的可行域阶梯：C=G^3；表 7 张；阶段 3 直方图前缀的 40 行切片 staging 需要 41*sLen <= pcap。"""
    rows = []
    pcap = 2048
    for G in (10, 11, 12, 13, 14, 16):
        C = G ** 3
        ccap = C + 8
        tabs = 7 * ccap * 4
        cg = (C + 7) // 8
        sLen = ((cg + 39) // 40) * 8
        stg = 41 * sLen
        rows.append(dict(G=G, C=C, ccap=ccap, tabs=tabs, d_tabs=tabs - 48608,
                         c8ok=(C % 8 == 0), sLen=sLen, stg=stg,
                         stgok=(stg <= pcap),
                         ub=167392 + (tabs - 48608),
                         ubok=(167392 + (tabs - 48608)) <= UB_CAP))
    return rows


# ============================================================ §0 门控
def part0_gates():
    print('=== 0) 四文件身份 / 闸门锚点 / 红线 / UB 台账（父包 = %s）===' % PARENT)
    want = ['op_host/radius.cpp', 'op_kernel/radius.cpp',
            'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']
    got = []
    for dp, dn, fn in os.walk(PKGDIR):
        for f in fn:
            rel = os.path.relpath(os.path.join(dp, f), PKGDIR).replace('\\', '/')
            if rel != 'NOTES.md':
                got.append(rel)
    if sorted(got) != sorted(want):
        fail('0a 包内非 NOTES 文件集不符：%s' % sorted(got))
    print('  0a 4 个上传文件齐备（NOTES.md 单独）')

    md5 = {}
    tot = 0
    for rel in want:
        b = io.open(os.path.join(PKGDIR, rel.replace('/', os.sep)), 'rb').read()
        tot += len(b)
        md5[rel] = hashlib.md5(b).hexdigest()
        if b'\r\n' in b:
            fail('0b %s 含 CRLF' % rel)
    print('  0b 合计 %d B（红线 390000）、无 CRLF、md5：' % tot)
    for rel in want:
        print('       %-32s %d B  %s' % (rel, os.path.getsize(os.path.join(PKGDIR, rel.replace('/', os.sep))),
                                        md5[rel]))
    if tot >= 390000:
        fail('0b 4 文件合计 %d B 越 390 KB 红线' % tot)

    # 0c 三个文件与父包逐字节相同；内核必须**不同**（否则机制没装）
    same3 = ['op_host/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']
    for rel in same3:
        a = io.open(os.path.join(PKGDIR, rel.replace('/', os.sep)), 'rb').read()
        b = io.open(os.path.join(PARDIR, rel.replace('/', os.sep)), 'rb').read()
        if a != b:
            fail('0c %s 与父包不一致（本包唯一变量只应在 kernel）' % rel)
    kb = io.open(KERNEL, 'rb').read()
    pb = io.open(PART_KERNEL, 'rb').read()
    if kb == pb:
        fail('0c 内核与父包逐字节相同 ⇒ Route A 机制没装')
    print('  0c host/tiling.h/tiling_key 与父包逐字节相同；内核 %d -> %d B（%+d）'
          % (len(pb), len(kb), len(kb) - len(pb)))

    # 0d 语义锚点（不许漂移的判据串）
    k = read_txt(KERNEL)
    anchors = [
        ('G/C 赋值', 'int32_t G = (DD == 2) ? 32 : 10;'),
        ('G/C 赋值', 'int32_t C = (DD == 2) ? 1024 : 1000;'),
        ('spOK 判据', 'bool spOK = useHalo ? true : ((qn >= 2) && (real >= 64) && (al64 <= (int32_t)RadiusCsrUB<DD>::nmax));'),
        ('qsWant 判据', 'const bool qsWant = (qn < 8) && (al64 >= 512) && (!a.ignSame) && (!useHalo);'),
        ('qsArm 二选一', 'if (qsArm) { spOK = false; }'),
        ('池排序站点', 'RadiusSortPoolG<DD>(u, spPbase, al, u.sramp, u.off8)'),
        ('C 容量静态断言', 'RadiusCsrUB<3>::ccap >= 1729'),
        ('点/查询分区', 'q0 = (q0r / qa) * qa'),
        ('★ 7 张表', 'static constexpr int ntab = (DD == 2) ? 9 : 7;'),
        ('★ ΔcOff 装填', 'const int32_t rlen = u.cOff.GetValue((uint32_t)(cf0 + (xhi - xlo + 1))) - cs0;'),
        ('★ sStart 复用', 'const int32_t cstart = (DD == 3) ? sStart[s] : u.cOff.GetValue((uint32_t)sCell[s]);'),
        ('★ DD==2 tot 门', 'if (DD == 2) { Cast(totT, src, RoundMode::CAST_ROUND, C); }'),
        ('★ sscr 暂存', 'Adds(u.sscr, sramp, (int32_t)7, 256u);'),
        ('★ DD==3 峰值', 'static_assert(RadiusCsrUB<3>::ubEnd == 167392,'),
    ]
    for what, txt in anchors:
        if squash(txt) not in squash(k):
            fail('0d 找不到锚点「%s」：%s' % (what, txt[:70]))
    print('  0d 14 条判据串逐字在位（8 条父包语义锚 + 6 条 v2137 机制锚）')

    # 0e 不许多加屏障 / 探针（屏障只在最外层这道纪律的机器可查部分）
    kp = read_txt(PART_KERNEL)
    ns = strip_comments(k).count('syncAll();')
    np_ = strip_comments(kp).count('syncAll();')
    pn = k.count('RadiusProbeHook(')
    pp = kp.count('RadiusProbeHook(')
    if ns != np_:
        fail('0e syncAll() 数 %d != 父包 %d ⇒ 加了屏障' % (ns, np_))
    if pn != pp:
        fail('0e 探针数 %d != 父包 %d ⇒ 插桩会改变驱动读数口径' % (pn, pp))
    print('  0e syncAll() = %d 道 == 父包、RadiusProbeHook = %d 处 == 父包' % (ns, pn))

    # 0f 红线（AICore 语法与禁用手法）
    kk = strip_comments(k)
    hk = strip_comments(read_txt(V.HOST))
    reds = [
        ('Duplicate<int64_t>', 'Duplicate<int64_t>'),
        ('CAST_FLOOR', 'CAST_FLOOR'),
        ('Muls<int32_t>', 'Muls<int32_t>'),
        ('Select(', 'Select('),
    ]
    for what, txt in reds:
        if txt in kk:
            fail('0f 红线：内核里出现禁用构造 %s' % what)
    # workspace 恒 0 在 **host** 侧（内核里没有 GetWorkspaceSizes）
    if squash('currentWorkspace[0] = 0;') not in squash(hk):
        fail('0f 红线：host 侧 workspace 必须恒 0（找不到 `currentWorkspace[0] = 0;`）')
    # (float)(<无符号…>) 强转：本仓最贵的编译门禁盲点（AGENTS §4 第 7 条）。
    #   纯词法判不出有符号性 ⇒ 做法是**逐个举例并要求人工签核**：白名单里每条必须写清为什么是有符号。
    import re
    FLOAT_CAST_WL = {
        '(float)(gn[0] - 1)': 'gn 是 int32_t[3]（L4117）⇒ int32_t - int ⇒ 有符号，合法',
        '(float)(gn[1] - 1)': '同上',
        '(float)(gn[2] - 1)': '同上',
    }
    bad = re.findall(r'\(float\)\([A-Za-z_][A-Za-z0-9_\[\]\.\-> ]*\)', kk)
    bad = [b for b in bad
           if not b.startswith('(float)(int32_t)') and not b.startswith('(float)(int64_t)')
           and b not in FLOAT_CAST_WL]
    if bad:
        fail('0f 红线：(float)(<表达式>) 强转 %d 处未签核（可能是 unsigned⇒float，判题机编译错误）：%s'
             % (len(bad), bad[:5]))
    print('  0f 红线 5 条：无 Duplicate<int64>/CAST_FLOOR/Muls<int32>/Select(/未签核 float 强转；'
          'host workspace=0 在位（float 强转白名单 %d 条已签核）' % len(FLOAT_CAST_WL))

    # 0g UB 台账（Python 独立重算 == 内核 static_assert 的钉死值）
    d2, d3 = ub_ledger(2), ub_ledger(3)
    pins2 = dict(oPX=46080, oHT=144896, oHV=169472, oR3=172544, ubEnd=188928, spBOff=30720)
    for k2, v2 in pins2.items():
        if d2[k2] != v2:
            fail('0g DD==2 台账重算 %s=%d != 钉死值 %d' % (k2, d2[k2], v2))
    pins3 = dict(oPX=48608, ubEnd=167392)
    for k3, v3 in pins3.items():
        if d3[k3] != v3:
            fail('0g DD==3 台账重算 %s=%d != 钉死值 %d' % (k3, d3[k3], v3))
    if d3['ubEnd'] > UB_CAP or d3['ubEnd'] % 32:
        fail('0g DD==3 ubEnd=%d 越界或非 32 B 对齐' % d3['ubEnd'])
    print('  0g UB 台账（Python 重算，与内核 static_assert 逐值一致）：')
    print('       DD   ntab ccap pcap nmax |   oPX    oHT    oR3    oSR    oSA    oSB   ubEnd  余量')
    for dd, d in ((2, d2), (3, d3)):
        print('       %d    %d  %4d %4d %4d | %6d %6d %6d %6d %6d %6d %7d %6d'
              % (dd, d['ntab'], d['ccap'], d['pcap'], d['nmax'], d['oPX'], d['oHT'], d['oR3'],
                 d['oSR'], d['oSA'], d['oSB'], d['ubEnd'], UB_CAP - d['ubEnd']))

    # 0h 格数 G 的可行域阶梯（这是"为什么本包**不**抬 G"的量化依据）
    print('  0h 格数阶梯（C=G^3、7 张表、阶段 3 直方图 40 行切片 41*sLen<=pcap=2048）：')
    print('       G     C  ccap   7表字节  Δ表   C%8==0  sLen 41*sLen<=2048  ubEnd<=192512  可行?')
    for r in g_ladder():
        ok = r['c8ok'] and r['stgok'] and r['ubok']
        print('       %-2d %5d %5d %7d %+6d   %-6s %4d   %-11s %-13s %s'
              % (r['G'], r['C'], r['ccap'], r['tabs'], r['d_tabs'], r['c8ok'], r['sLen'],
                 r['stgok'], r['ubok'], 'YES' if ok else 'no'))
    feas = [r['G'] for r in g_ladder() if r['c8ok'] and r['stgok'] and r['ubok']]
    print('       ⇒ 可行 G = %s；父包已选 C=1728（G=12）⇒ **本包无分辨率可抬**' % feas)
    if 12 not in feas or 13 in feas or 14 in feas:
        fail('0h 阶梯结论与 NOTES 不一致（可行 G=%s）' % feas)


# ============================================================ §1 编译
def compile_pkg(tag, vec, drv, kernel=None):
    old = V.KERNEL
    if kernel is not None:
        V.KERNEL = kernel
    try:
        return V.compile_tu(tag, vec, drv)
    finally:
        V.KERNEL = old


# ============================================================ §2 CSR 矩阵
# 列：name, n, m, d, k, r, fp16, ign, same, hot, exp_ok40, kind
#   exp_ok40 = -1 ⇒ 不校验核数（m<40 时"零查询核"是否算 ok 由父包决定，不是本包的语义）
CSR_CASES = list(V.CSR_CASES) + [
    # ---- [v2137] int16 溢出守卫档：hot=1 把 7n/8 个点塞进 ±0.012 ----
    #   n=65536 ⇒ 极少数格里堆积 ≈57344 点 > 32767 = int16 上界；同时 `cOff` 的**全局**偏移一路
    #   爬到 65536 ⇒ 若把 `cTot`/`cOff` 存成 int16，从第 32767 点之后的所有格起点都会静默回绕。
    #   这正是"int16 压缩"唯一会炸的形态，而本包用 int32 `ΔcOff` 读它 ⇒ 必须 A==B 且 unwritten=0。
    #   ⚠️ **m 必须够大**：实测 `m=40` 时 CSR 臂根本没进（`ok=0`，`gs=cp=part=0`，走的是别的回退臂），
    #   那种用例只证回退路径同级、不证池装填 ⇒ 统一用 `m=5120`（实测 `ok=40 / part=128`）。
    ('ovf-hot-d3',      65536,  5120, 3, 64, 0.1260, 1, 0, 1, 1, 1, 'OVF'),
    ('ovf-hot-d3-f32',  65536,  5120, 3, 64, 0.1260, 0, 0, 1, 1, 1, 'OVF'),
    ('ovf-hot-d3-ign',  65536,  5120, 3, 64, 0.1260, 1, 1, 1, 1, 1, 'OVF'),
    ('ovf-hot-d2',      40960,  2048, 2, 64, 0.1260, 0, 0, 1, 1, 1, 'OVF'),
    ('ovf-hot-d3-r2',   65536,  5120, 3, 64, 2.0000, 1, 0, 1, 1, -1, 'OVF'),
    # ---- 少量查询（CSR 臂未进，只证回退路径一级）----
    ('m1-d3',           61440,     1, 3, 64, 0.1000, 1, 0, 0, 0, -1, 'EDGE'),
    ('m39-d3',          61440,    39, 3, 64, 0.1000, 1, 0, 0, 0, -1, 'EDGE'),
    ('m40-d3',          61440,    40, 3, 64, 0.1000, 1, 0, 0, 0, -1, 'EDGE'),
    ('m41-d3',          61440,    41, 3, 64, 0.1000, 1, 0, 0, 0, -1, 'EDGE'),
    ('m513-d3',         61440,   513, 3, 64, 0.1000, 1, 0, 0, 0, -1, 'EDGE'),   # 实测 ok=0：CSR 臂未进
    # ---- 极端稀疏 / 极端稠密 ----
    ('d3-r001',         61440,  5120, 3, 64, 0.0100, 1, 0, 0, 0, 1, 'CSR'),
    ('d3-r2000',        61440,  1024, 3, 64, 2.0000, 1, 0, 0, 0, 0, 'FB'),
    ('d3-f32-r2000',    61440,  1024, 3, 64, 2.0000, 0, 0, 0, 0, 0, 'FB'),
]


def part2_csr(exeA, exeB):
    print('\n=== 2) 40 线程真同步 CSR：c3/c4/c5 密度矩阵 + int16 溢出守卫 + 查询数边界 ===')
    ncsr = nfb = novf = 0
    for (name, n, m, d, k, r, f16, ign, same, hot, exp_ok40, kind) in CSR_CASES:
        outA = os.path.join(OUTD, '%s_A.bin' % name)
        outB = os.path.join(OUTD, '%s_B.bin' % name)
        args = [n, m, d, k, '%.6f' % r, f16, ign, same, hot]
        pA = run(exeA, args, outA)
        pB = run(exeB, args, outB)
        if pA.returncode != 0 or pB.returncode != 0:
            fail('%s: exec rcA=%d rcB=%d errB=%s' % (name, pA.returncode, pB.returncode,
                                                     (pB.stderr or '').strip()[-300:]))
            continue
        bA = io.open(outA, 'rb').read()
        bB = io.open(outB, 'rb').read()
        eq = (bA == bB)
        line = ''
        for ln in (pB.stdout or '').splitlines():
            if ln.startswith('CSR '):
                line = ln
        ok_cnt, unw0, unw1, viol, nqsum = -1, -1, -1, -1, -1
        for tok in line.split():
            if tok.startswith('ok='):        ok_cnt = int(tok.split('=')[1])
            elif tok.startswith('unwritten0='): unw0 = int(tok.split('=')[1])
            elif tok.startswith('unwritten1='): unw1 = int(tok.split('=')[1])
            elif tok.startswith('viol='):    viol = int(tok.split('=')[1])
            elif tok.startswith('nqsum='):   nqsum = int(tok.split('=')[1])
        # 父包 CSR_CASES 的第 11 列是**标志**（1 = 40 核全进 / 0 = 全核一致回退），本脚本沿用；
        #   -1 = 不校验核数（m<40 时"零查询核"算不算 ok 属父包语义，不在本包变量内）。
        ok_ok = True if exp_ok40 < 0 else (ok_cnt == (40 if exp_ok40 else 0))
        passed = eq and ok_ok and (unw0 == 0) and (unw1 == 0) and (viol == 0) and (nqsum == m)
        if kind == 'OVF':
            novf += 1
        elif exp_ok40 == 1:
            ncsr += 1
        else:
            nfb += 1
        print('  %-16s %-4s n=%-5d m=%-5d d=%d k=%-2d f16=%d ign=%d hot=%d A==B:%-5s ok=%2s unw=%d/%d viol=%d nq=%d %s'
              % (name, kind, n, m, d, k, f16, ign, hot, str(eq),
                 ('*' if exp_ok40 < 0 else '%2d' % ok_cnt), unw0, unw1, viol, nqsum,
                 'PASS' if passed else 'FAIL'))
        if not passed:
            fail('%s(eq=%s,ok=%d/%s,unw=%d/%d,viol=%d,nq=%d/%d)'
                 % (name, eq, ok_cnt, exp_ok40, unw0, unw1, viol, nqsum, m))
    print('  汇总：进 CSR %d 例 / 一致回退或边界 %d 例 / 溢出守卫 %d 例（ok 列 `*` = 不校验核数）'
          % (ncsr, nfb, novf))


# ============================================================ §4 过采样与阶段工作量 A/B
OV_CASES = ['c5-r100', 'c5-r030', 'c5-f32-r100', 'c4-r126', 'c3-r126', 'd3-r001', 'ovf-hot-d3']
PROBE_PATCH = ('" | v2108 aln_n=%lld aln_rem=%lld", pb2[4], pb2[5]);',
               '" | v2108 aln_n=%lld aln_rem=%lld nsl=%lld useddiv8=%lld", pb2[4], pb2[5], pb2[6], pb2[7]);')


def part4_oversampling(exe_new):
    print('\n=== 4) 过采样 / 阶段 5 工作量：v2137 vs 父包 %s（装置级计数，不是性能证据）===' % PARENT)
    drv = ch.DRV
    if drv.count(PROBE_PATCH[0]) != 1:
        fail('4 探针打印锚点命中 %d 次（要求 1）⇒ 无法读 Σnsl/Σused' % drv.count(PROBE_PATCH[0]))
        return
    drv = drv.replace(PROBE_PATCH[0], PROBE_PATCH[1])
    exe_par = compile_pkg('csr_PARENT', True, drv, kernel=PART_KERNEL)
    exe_new = compile_pkg('csr_PROBE', True, drv)          # ← v2137 也必须用打了补丁的驱动
    print('  %-14s %-8s %7s %7s %9s %10s %9s %8s'
          % ('case', 'pkg', 'Σqn', 'Σrun', 'Σ池lane', 'cand/查询', 'vs k=64', '反解C'))
    rows = {}
    for nm in OV_CASES:
        cs = [c for c in CSR_CASES if c[0] == nm]
        if not cs:
            fail('4 用例 %s 不在 CSR_CASES 里' % nm)
            continue
        (name, n, m, d, k, r, f16, ign, same, hot, _e, _kind) = cs[0]
        rpc = 3 if d == 2 else 9        # 每格合并后的 run 数（D=2 按行合并成 3 条、D=3 成 9 条）
        args = [n, m, d, k, '%.6f' % r, f16, ign, same, hot]
        rec = {}
        for tag, exe in (('v2137', exe_new), ('parent', exe_par)):
            o = os.path.join(OUTD, 'ov.%s.%s.bin' % (name, tag))
            p = run(exe, args, o)
            if p.returncode != 0:
                fail('4 %s/%s 运行失败 %s' % (name, tag, (p.stderr or '')[-200:]))
                continue
            pb = {}
            for ln in (p.stdout or '').splitlines():
                if ln.startswith('PROBE '):
                    for tok in ln.split():
                        if '=' in tok:
                            a2, b2 = tok.split('=', 1)
                            pb[a2] = b2
            rec[tag] = (pb, io.open(o, 'rb').read())
        if len(rec) != 2:
            continue
        rows[name] = rec
        out_eq = rec['v2137'][1] == rec['parent'][1]
        if not out_eq:
            fail('4 %s：v2137 与父包输出不逐字节相同（Route A 必须是精确替换）' % name)
        for tag in ('v2137', 'parent'):
            pb = rec[tag][0]
            qn = int(pb.get('part', '0'))
            nsl = int(pb.get('nsl', '0'))
            ud8 = int(pb.get('useddiv8', '0'))
            used = ud8 * 8
            # 每查询候选数 = 该查询所在格的邻域池 lane 数 = rpc * (Σlane / Σrun)
            cand = (rpc * used / nsl) if nsl else 0.0
            # 自检：27 格盒（D=3）/ 9 格盒（D=2）的均匀点集 ⇒ 池 lane = nbox*n/C，反解 C 应与运行期选档一致
            nbox = 9 if d == 2 else 27
            impC = (nbox * n / cand) if cand else 0.0
            print('  %-14s %-8s %7d %7d %9d %10.1f %8.2fx %8.0f'
                  % (name, tag, qn, nsl, used, cand, cand / float(k), impC))
        a, b = rec['v2137'][0], rec['parent'][0]
        same_lane = (a.get('useddiv8') == b.get('useddiv8')) and (a.get('nsl') == b.get('nsl'))
        print('       ⇒ 输出逐字节相同=%s；Σ池lane/Σrun 与父包%s'
              % (out_eq, '完全一致（ΔcOff 替换是**无足迹**等价的）' if same_lane
                 else '**不同** ⇒ 需解释'))
        if not same_lane:
            fail('4 %s：池足迹与父包不同（useddiv8 %s vs %s / nsl %s vs %s）'
                 % (name, a.get('useddiv8'), b.get('useddiv8'), a.get('nsl'), b.get('nsl')))
    # 过采样解析式（6.45*(cs/r)^3，D=3）与实测比值并置：说明"抬 G"是唯一降过采样的杠杆
    print('  参考解析式（D=3，均匀分布、球半径 r、格边 cs=max(span/G, r)、span=18.6r）：')
    for G in (10, 12, 13, 14, 16):
        cs = max(18.6 / G, 1.0)
        print('       G=%-2d  cs/r=%.2f  球内候选/格 = 6.45*(cs/r)^3 = %.1fx 的 k'
              % (G, cs, 6.45 * cs ** 3))
    print('       ⇒ 抬 G 才会降过采样，但 0h 阶梯证明可行 G 只有 10/12，而 c5 已选 12')


# ============================================================ main
def main():
    want = (0, 1, 2, 3, 4)
    if '--only' in sys.argv:
        want = tuple(int(t) for t in sys.argv[sys.argv.index('--only') + 1].split(','))
    if 0 in want:
        part0_gates()
    exeA = exeB = None
    if 1 in want or 2 in want or 4 in want:
        print('\n=== 编译（scalar A / vector B）===')
        exeA = compile_pkg('csr_A', False, ch.DRV)
        exeB = compile_pkg('csr_B', True, ch.DRV)
    if 1 in want:
        exeU = compile_pkg('us4_B', True, V.DRV_US4)
        print('\n=== 1) us4 四格 + 多批 seg 回归 ===')
        pu = subprocess.run([exeU], capture_output=True, text=True, encoding='utf-8', errors='replace')
        print(pu.stdout.rstrip())
        if pu.returncode != 0:
            fail('1 us4 回归失败 rc=%d %s' % (pu.returncode, (pu.stderr or '')[-400:]))
    if 2 in want:
        part2_csr(exeA, exeB)
    if 3 in want:
        print('\n=== 3) 复用 v2134 的 29 用例矩阵（A 标量链 vs B 向量臂，bn=1 与 bn=40 = 58/58）===')
        V.part3_matrix()
    if 4 in want:
        part4_oversampling(exeB)
    print('\n=== SUMMARY ===')
    if FAILS:
        print('RESULT: FAIL (%d)' % len(FAILS))
        for f in FAILS[:30]:
            print('   - ' + f)
        sys.exit(1)
    print('RESULT: PASS（四文件身份 / 14 条锚点 / 红线 / UB 台账 / CSR 密度+溢出守卫矩阵 / 58 用例 / 过采样 A/B）')


if __name__ == '__main__':
    main()
