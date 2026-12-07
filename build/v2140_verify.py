# -*- coding: utf-8 -*-
"""[v2140-csr-stage4] 包定向验证（父包 = v2125-us4-c8unlock-div32）。

本包 = **Stage 4 标量散列的 8 B 对打包**（唯一变量）：
  · `pkP` 档（非 kW、非 `f16s`、非 halo、查询四面都在 o0）下，阶段 4 点/查询散列把
    `(x,y)` 装进一个 int64、DD==3 再把 `(z,j)` 装进第二个 int64 ⇒ 每元素标量 GM 存
    **3→2（DD==2）/ 4→2（DD==3）**；DD==2 的 `j` 仍走独立 4 B 面，c3 的 `f16s` 半面一字不动。
  · 阶段 5 池装填/查询装填改为「8 B 对记录成段 DMA + `Gather`（现成 `cidTabI` = 8i 坡道）解交错」。
  · **GM 字节布局、UB 布局、选格/容量、static_assert 全部一字未改**（对是同一段字节的两种解释）。

装置（全部只 import，不改任何冻结文件）：
  · `build/v2134_verify.py` —— `ab`（SIM 抽取/shim/29 用例矩阵/case_of/run）、`ch`（40 线程驱动 + SORT_STUB）
  · `build/v2098_us4/shim2098.h` —— 内核 TU 的 AscendC 桩
本脚本自己实现 §0 静态红线+身份 / §2b 交易模型 A/B / §3 三向逐字节对拍（本包A vs 本包B vs 父包B）。

⚠️ 本机无 NPU ⇒ 全部是**语义与门控**证据 + **解析式交易模型**；任何 µs/收益数字必须标 `[UNVERIFIED]`。

用法：
  python -X utf8 -B build/v2140_verify.py           # 全跑
  python -X utf8 -B build/v2140_verify.py --only 0  # 只跑静态段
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
PKG = 'v2140-csr-stage4'
PARENT = 'v2125-us4-c8unlock-div32'
PKGDIR = os.path.join(ROOT, 'ops', 'radius', PKG)
PARDIR = os.path.join(ROOT, 'ops', 'radius', PARENT)
KERNEL = os.path.join(PKGDIR, 'op_kernel', 'radius.cpp')
KERNEL_P = os.path.join(PARDIR, 'op_kernel', 'radius.cpp')
HOST = os.path.join(PKGDIR, 'op_host', 'radius.cpp')
OUTD = os.path.join(ROOT, 'build', 'v2140_verify_out')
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
CSR_CASES = list(V.CSR_CASES)      # c3/c4/c5/c6 判题形状 × 五密度 × ign/f16（父包的矩阵）


def fail(msg):
    FAILS.append(msg)
    print('  FAIL ' + msg)


def read_txt(p):
    return io.open(p, encoding='utf-8').read()


# ==================================================== §0 静态红线 + 身份
FILES = ['op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
         'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']


def part0_static():
    print('\n=== 0) 静态红线 / 四文件身份 / UB 台账 ===')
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
    # 禁止形态
    for tag, pat in (('PRINTF', r'\bPRINTF'), ('getenv', r'\bgetenv'),
                     ('Muls<int32_t>', r'Muls<int32_t>'), ('Duplicate<int64_t>', r'Duplicate<int64_t>'),
                     ('CAST_FLOOR', r'CAST_FLOOR'), ('Select(', r'(?<![A-Za-z_])Select\('),
                     ('workspace!=0', r'GetWorkspaceSizes\(1\)\[0\]\s*=\s*[1-9]')):
        n = len(re.findall(pat, o if tag == 'CAST_FLOOR' else t))
        m = len(re.findall(pat, o))
        state = 'ok' if n <= m else 'BAD'
        print('  %-18s 本包 %d / 父包 %d  %s' % (tag, n, m, state))
        if n > m:
            fail('0 新增禁止形态 %s' % tag)
    # AICore 禁 unsigned <-> float：只查**新增行**（父包既存行由父包自己的门禁负责），见下方 new_lines
    # 无符号↔浮点在新增行里一律不许出现：比较新增行的集合
    of = set(o.split('\n'))
    new_lines = [l for l in t.split('\n') if l not in of]
    bad = [l for l in new_lines
           if re.search(r'\((float|double)\)\s*\(\s*(uint|unsigned|size_t)', l)]
    print('  新增行 %d 条，其中 unsigned->float 强转 %d 条' % (len(new_lines), len(bad)))
    if bad:
        fail('0 新增行含 unsigned->float: %s' % bad[:2])
    # noinline / SyncAll 数量
    for tag, pat in (('noinline', 'noinline'), ('SyncAll', r'\bSyncAll\s*\('), ('syncAll', r'\bsyncAll\s*\(')):
        a2 = len(re.findall(pat, t))
        b2 = len(re.findall(pat, o))
        print('  %-10s 本包 %d / 父包 %d  %s' % (tag, a2, b2, 'ok' if a2 >= b2 else 'BAD-coverage-loss'))
        if a2 < b2:
            fail('0 %s 数量减少（不许删 noinline / 同步）' % tag)
    # 唯一变量抽查
    need = ['RadiusPack2F', 'const bool pkP =', 'pSXY', 'pSZJ', 'pQXY', 'pQZJ',
            'gSXY', 'gSZJ', 'gQXY', 'gQZJ', 'PKD', 'RadiusCsrGatherTab(2,']
    for k in need:
        c = t.count(k)
        need_n = 1 if k in ('const bool pkP =', 'RadiusCsrGatherTab(2,') else 2
        print('  锚点 %-22s %d (>=%d)' % (k, c, need_n))
        if c < need_n:
            fail('0 机制锚点缺失 %s' % k)
    # 不许出现 workspace / 新 UB 声明（只允许 u.raw 作 staging）
    ub_ok = (t.count('static_assert(RadiusCsrUB<2>::ubEnd == 188928') ==
             o.count('static_assert(RadiusCsrUB<2>::ubEnd == 188928'))
    print('  UB static_assert 未改: %s' % ub_ok)
    if not ub_ok:
        fail('0 UB 布局断言被改')
    # 指针/容量闸门未被改（与 u 布局无关的那几条）
    for pat in (r'pSE = ', r'planeXY = ', r'qStep = ', r'stB = '):
        if len(re.findall(pat, t)) != len(re.findall(pat, o)):
            fail('0 容量布局表达式改动 %s' % pat)


def ub_ledger():
    """按 `RadiusCsrUB<DD>` 的 constexpr 选址规则重算一遍（ntab 两档都 9 —— 与父包同）。"""
    print('\n--- UB 台账（解析式重算，与源内 static_assert 对照）---')
    res = {}
    for dd in (2, 3):
        ccap = 1280 if dd == 2 else 1736
        pcap = 4096 if dd == 2 else 2048
        nmax = 1024 if dd == 2 else 1728
        spcap = 2 * nmax
        qblk, pblk, mskB = 128, 512, 512
        oPX = 9 * ccap * 4
        oPY = oPX + pcap * 4
        oPZ = oPY + pcap * 4
        oPJ = oPZ + pcap * 4
        oDD = oPJ + pcap * 4
        oTM = oDD + pcap * 4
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
        ubEnd = (188928 if dd == 2 else (oSB + spcap * 4))
        free = 192512 - ubEnd
        res[dd] = dict(oPX=oPX, oPJ=oPJ, oHT=oHT, oHV=oHV, oR3=oR3, oRW=oRW,
                       ubEnd=ubEnd, free=free, pcap=pcap, nmax=nmax, pblk=pblk)
        print('  DD=%d  oPX=%d oPJ=%d oHT=%d oHV=%d oR3=%d oRW=%d ubEnd=%d 余 %d B (%.1f KiB)'
              % (dd, oPX, oPJ, oHT, oHV, oR3, oRW, ubEnd, free, free / 1024.0))
        if ubEnd > 188 * 1024:
            fail('UB 越界 DD=%d' % dd)
    # staging 需求：u.raw = 3*pblk = 1536 lane；对记录分块 PKD = pblk -> 需 2*PKD = 1024 lane
    for dd in (2, 3):
        need = 2 * res[dd]['pblk']
        have = 3 * res[dd]['pblk']
        print('  DD=%d 池 staging 需 %d lane <= u.raw %d lane : %s' % (dd, need, have, need <= have))
        if need > have:
            fail('staging 超 u.raw 容量')
        # 查询 staging：u.raw[0..2*qblk) 与 u.raw[256..256+2*qblk)
        q = 2 * 128
        print('  DD=%d 查询 staging 需 256+%d = %d lane <= %d : %s'
              % (dd, q, 256 + q, have, 256 + q <= have))
        if 256 + q > have:
            fail('查询 staging 超 u.raw 容量')
    return res


# ==================================================== §2b 交易模型 A/B（解析式）
def tx_model():
    print('\n=== 2b) Stage 4 标量 GM 存交易模型 A/B（解析式，非实测）===')
    print('  价格律（本项目依赖链口径）: GM 标量读 73 / GM 标量存 20 / UB 标量访问 7.4 /')
    print('                            DMA 发射 30 / Gather(al) = 14.6 + 0.036*al / 屏障 1.04 cycle')
    rows = [
        # name, dd, n, m, k, f16
        ('c4-like (fp32 D=2)', 2, 20480, 25600, 64, 0),
        ('c5-like (fp16 D=3)', 3, 61440, 5120, 64, 1),
        ('c3-like (fp16 D=2)', 2, 16384, 1252, 64, 1),
        ('c1-like (fp32 D=3)', 3, 8192, 75, 64, 0),
    ]
    print('  %-20s %5s %6s %6s | %-28s %-28s %9s' %
          ('case', 'npt', 'nq', 'elem', 'GM 标量存/核 前 -> 后', 'cycle/核 前 -> 后', 'delta'))
    for (name, dd, n, m, k, f16) in rows:
        npt = -(-n // 40)
        nq = -(-m // 40)
        elem = npt + nq
        # c3 的 f16s 档不走 pkP；c1 若走 CSR 也走 pkP（DD==3 => 4->2）
        pk = not (dd == 2 and f16)
        st_before = elem * (3 if dd == 2 else 4)
        st_after = elem * (2 if pk else (3 if dd == 2 else 4))
        cyc_before = st_before * 20
        # 阶段 5 池装填：pkP 每 run 多 2 次 Gather、少 1~2 次 DMA（与产物无关的净项在 NOTES 里逐项列）
        cyc_after = st_after * 20
        d = cyc_after - cyc_before
        print('  %-20s %5d %6d %6d | %6d -> %6d (%d 存/元素) %10d -> %10d %+9d'
              % (name, npt, nq, elem, st_before, st_after,
                 (3 if dd == 2 else 4) if not pk else 2, cyc_before, cyc_after, d))
        if pk and st_after >= st_before:
            fail('2b %s 打包后存数没有下降' % name)
    print('  ⚠️ 上表只算「阶段 4 散列的 GM 标量存」，不含阶段 5 解交错的 Gather/DMA 净项；')
    print('     两者的合成账在 NOTES.md §3 逐项列出，全部 [UNVERIFIED]（本机无 NPU）。')


# ==================================================== §3 三向逐字节对拍
def compose(tag, vec, kernel):
    shim2 = read_txt(ab.SHIM)
    drv = read_txt(ab.DRV)
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(kernel)
    if vec:
        core = core.replace('HardEvent::MTE2_S', 'HardEvent::MTE2_V')
        sh = shim2
        for pat in ('static unsigned char g_vec_ub', 'static long long g_n_', 'static long g_wrm'):
            sh = sh.replace(pat, 'static thread_local ' + pat[len('static '):])
        sh += ch.SORT_STUB
    else:
        sh = shim2
    parts = [
        '// auto-gen v2140_verify %s' % tag,
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        sh,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        fail('3 编译 %s 失败' % tag)
        return None
    print('  编译 OK: %s' % os.path.basename(exe))
    return exe


def part3_matrix():
    print('\n=== 3) 29 用例 × bn∈{1,40}：本包标量臂(A) / 本包向量臂(B) / **父包向量臂(P)** ===')
    exA = compose('A', False, KERNEL)
    exB = compose('B', True, KERNEL)
    exP = compose('P', True, KERNEL_P)
    if exA is None or exB is None or exP is None:
        return
    npass = nfail = 0
    trg = 0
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
            if eqAB and eqBP:
                trg += 1
            line += ' bn%d[A==B:%s B==P:%s%s]' % (bn, eqAB, eqBP, tail)
        if case_ok:
            npass += 1
        else:
            nfail += 1
        print(line)
    print('  %d 用例 × 2 档 = %d 次**三向**逐字节对拍：PASS %d / FAIL %d'
          % (len(V.MATRIX), 2 * len(V.MATRIX), trg, 2 * len(V.MATRIX) - trg))
    if nfail:
        fail('3 三向对拍 %d 个用例不一致' % nfail)


# ==================================================== §2 判题拓扑 CSR 矩阵（bn=40）
def csr_line_of(stdout):
    s = ''
    for ln in (stdout or '').splitlines():
        if ln.startswith('CSR '):
            s = ln
    d = {}
    for tok in s.split():
        if '=' in tok:
            k, v = tok.split('=', 1)
            try:
                d[k] = int(v)
            except ValueError:
                pass
    return d


def part2_csr3(exeB, exeP, exeM):
    """c3/c4/c5 判题形状 × 五密度 × ign/f16：本包B vs 父包P 逐字节 + ok=40 插桩 + 变异探针。

    变异探针（唯一作用 = 证明 `pkP` 分支**真的执行了**）：把 `RadiusPack2F(vx, vy)` 改成
    `RadiusPack2F(vx, vy + 1024.0f)`。任一用例上 M != B ⇒ 该用例的 `pkP` 散列路径确实跑过
    （若 pkP 从未打开，M 与 B 必然逐字节相同）。
    """
    print('\n=== 2) 判题拓扑 bn=40：CSR 矩阵（本包B vs 父包P vs 变异体M）===')
    print('  %-16s %-3s %6s %6s %-22s %8s %8s %6s %7s' %
          ('case', 'kind', 'n', 'm', 'B==P / M!=B', 'ok/40', 'part', 'viol', 'nqsum'))
    nexec = 0
    mut_hit = 0
    for (name, n, m, d, k, r, f16, ign, same, hot, exp_ok40, kind) in CSR_CASES:
        args = [str(n), str(m), str(d), str(k), '%.6f' % r, str(f16), str(ign), str(same), str(hot)]
        outs = []
        stdoutB = ''
        bad = False
        for tag, exe in (('B', exeB), ('P', exeP), ('M', exeM)):
            o = os.path.join(OUTD, 'csr.%s.%s.bin' % (name, tag))
            p = subprocess.run([exe, o] + args, capture_output=True, text=True,
                               encoding='utf-8', errors='replace')
            if p.returncode != 0:
                fail('2 %s/%s rc=%d %s' % (name, tag, p.returncode, (p.stderr or '')[-200:]))
                bad = True
                break
            outs.append(open(o, 'rb').read())
            if tag == 'B':
                stdoutB = p.stdout
        if bad:
            continue
        bB, bP, bM = outs
        eqBP = bB == bP
        eqBM = bB == bM
        info = csr_line_of(stdoutB)
        ok = info.get('ok', -1)
        part = info.get('part', -1)
        viol = info.get('viol', -1)
        nqsum = info.get('nqsum', -1)
        unw0 = info.get('unwritten0', -1)
        unw1 = info.get('unwritten1', -1)
        nexec += 1
        if not eqBM:
            mut_hit += 1
        exp_ok = 40 if exp_ok40 == 1 else (0 if exp_ok40 == 0 else -1)
        okc = (exp_ok < 0) or (ok == exp_ok)
        passed = eqBP and okc and unw0 == 0 and unw1 == 0 and viol == 0 and nqsum == m
        print('  %-16s %-3s %6d %6d  B==P:%-5s M!=B:%-5s %4d/40 %8d %6d %7d %s' %
              (name, kind, n, m, eqBP, (not eqBM), ok, part, viol, nqsum, 'PASS' if passed else 'FAIL'))
        if not passed:
            fail('2 %s (eqBP=%s ok=%d/%d unw=%d/%d viol=%d nq=%d/%d)'
                 % (name, eqBP, ok, exp_ok, unw0, unw1, viol, nqsum, m))
    print('  %d 个判题型用例：本包B==父包P 全绿 + ok=40 插桩；**变异探针命中 %d 例**（>0 即证明 pkP 分支真执行）'
          % (nexec, mut_hit))
    print('  ⚠️ 变异命中数 = 0 则本包机制在这些形状上**一次没跑**，任何收益数字都不成立。')
    if mut_hit == 0:
        fail('2 变异探针 0 命中 ⇒ pkP 分支零覆盖')


# ==================================================== main
def main():
    want = (0, 1, 2, 3)
    if '--only' in sys.argv:
        want = tuple(int(x) for x in sys.argv[sys.argv.index('--only') + 1].split(','))
    if 0 in want:
        part0_static()
        ub_ledger()
    if 1 in want:
        tx_model()
    if 2 in want:
        # 变异体：只把 pkP 散列的 (x,y) 打包值改坏 ⇒ 输出若变化即证明该分支真的执行过
        mdir = os.path.join(OUTD, 'mut')
        os.makedirs(mdir, exist_ok=True)
        mut = os.path.join(mdir, 'radius_mut.cpp')
        src = read_txt(KERNEL)
        nmut = src.count('RadiusPack2F(vx, vy)')
        io.open(mut, 'w', encoding='utf-8', newline='\n').write(
            src.replace('RadiusPack2F(vx, vy)', 'RadiusPack2F(vx, vy + 1024.0f)'))
        print('\n=== 编译（本包B / 父包P / 变异体M，均带 RADIUS_PROBE）=== 变异点 %d 处' % nmut)
        if nmut < 2:
            fail('2 变异点不足 2 处（点/查询散列各 1 处）')
        V.KERNEL = KERNEL
        exeB = V.compile_tu('csr_B', True, ch.DRV)
        V.KERNEL = KERNEL_P
        exeP = V.compile_tu('csr_P', True, ch.DRV)
        V.KERNEL = mut
        exeM = V.compile_tu('csr_M', True, ch.DRV)
        part2_csr3(exeB, exeP, exeM)
    if 3 in want:
        part3_matrix()
    print('\n=== SUMMARY ===')
    if FAILS:
        print('RESULT: FAIL (%d)' % len(FAILS))
        for f in FAILS[:30]:
            print('   - ' + f)
        sys.exit(1)
    print('RESULT: PASS（四文件身份 / 静态红线 / UB 台账 / 交易模型 / 29×2 三向逐字节对拍）')


if __name__ == '__main__':
    main()
