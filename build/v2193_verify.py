# -*- coding: utf-8 -*-
# =============================================================================
# v2193-c6-else-csr 的本机门禁（**只证语义与结构，不证时间**；本机无 NPU/CANN）
#
#   唯一变量（三处，全部只用 `kW` 门隔离）：
#     A. 重开 `kAny`（kernel L3935 / host L107）⇒ c6 形 100% 进 `RadiusGlobalCSR`
#     B. `shHist` 追加 `&& ((a.k & 7) == 0)`（kernel L4331）⇒ kW 强制走 `else` 支
#     C. 关掉 kW 垫存区（sN=1 / stg=false / qsMin=nqA，kernel L4057-4066）
#
#   本脚本做四件事：
#     ① 静态：4 文件体积/CRLF/md5、两个 tiling 头逐字节继承父包、禁用构造不新增、
#              `else` 支 32 B/容量对所有 C 的**解析式**审计；
#     ② bn=40（判题拓扑）全量跑：c6 kW 18 形 × 40 核**全部 ok=40** + Σnq==m
#              + `shHist==0` + `elseN==40` + 与**朴素 golden**（题面 first-K 扫描序）逐字节相同；
#     ③ c6 反例（k=8 / k=16 / D=3 / fp16）必须**不进 CSR**，且与父包逐字节相同；
#     ④ c3/c4/c5 回归：与父包（v2188）**逐字节相同**，且 `shHist` 仍为 40/40。
#
#   用法：python -X utf8 -B build/v2193_verify.py [--static] [--ab] [--ab 子串...]
# =============================================================================
import hashlib
import io
import os
import re
import sys
import types

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))

PKG = 'v2193-c6-else-csr'
PAR = 'v2188-c3-bulkarm'
KERN = 'op_kernel/radius.cpp'
HOST = 'op_host/radius.cpp'
UPL = [KERN, 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h', HOST]
CAP = 390000
OUTD = os.path.join(HERE, 'v2193_verify_out')
os.makedirs(OUTD, exist_ok=True)

# ------------------------------------------------------------------ 复用仪器 --
#   直接执行 v2188_verify.py 的源码（换掉模块名，避免跑它的 main），
#   拿它的 compose()/run()/ab/A —— 仪器口径与上一发**同一份字节**。
_src = io.open(os.path.join(HERE, 'v2188_verify.py'), encoding='utf-8').read()
_src = _src.replace('v2188_verify.py', 'v2193_verify.py')
V8 = types.ModuleType('v8')
V8.__file__ = os.path.join(HERE, 'v2188_verify.py')
exec(compile(_src, V8.__file__, 'exec'), V8.__dict__)
V8.OUTD = OUTD
V8.PKG = PKG
ab, A = V8.ab, V8.A


def ppath(pkg, rel):
    return os.path.join(ROOT, 'ops', 'radius', pkg, rel)


def rdb(p):
    return io.open(p, 'rb').read()


def md5b(b):
    return hashlib.md5(b).hexdigest()


FORBID = [('PRINTF(', r'PRINTF\s*\('), ('getenv', r'getenv'), ('exit(', r'\bexit\s*\(')]

# 本包应有的 12 个"记号"（改动落点，静态断言它们真的在）
MARKS = [
    ('kernel', '    const bool kAny = (DD == 2) && !FP16 && ((a.k & 7) != 0) && (a.k >= 3) && (a.k <= 63) &&'),
    ('kernel', '    if (a.m < ((kAny || !kW) ? (int64_t)512 : (int64_t)1024)) { return false; }'),
    ('kernel', '    if (kAny && a.m > (int64_t)163840) { return false; }'),
    ('kernel', '    const bool o1A = (((uint64_t)a.o1 & 31ull) == 0ull);'),
    ('kernel', '    if (!kW && ((uint64_t)a.o1 & 63u) != 0ull) { return false; }'),
    ('kernel', '        const int64_t nqMax = (m + 39) / 40 + (int64_t)qa - 1;'),
    ('kernel', '                const int32_t hN = (f16s || !o1A) ? 1 : 2;'),
    ('kernel', '                    const int32_t sN = 1;'),
    ('kernel', '                        const bool stg = false;'),
    ('kernel', '                        const int32_t qsMin = (int32_t)nqA;'),
    ('kernel', '    const bool shHist = (!useHalo) && (C >= 256) && ((C & 7) == 0) && ((a.k & 7) == 0);'),
    ('kernel', '    RadiusProbeHook(17, shHist ? 1 : 0);'),
    ('kernel', '        RadiusProbeHook(18, 1);'),
    ('host', '        const bool kAny_h = (dtype_x == ge::DT_FLOAT) && (d == 2) && ((k & 7) != 0) &&'),
    ('host', '                                (m >= ((kAny_h || !kW_h) ? 512 : 1024)) &&'),
    ('host', '                                 kAny_h) &&'),
]


def sec_static():
    print('=' * 124)
    print('① 静态门：4 文件体积 / CRLF / md5 / 父包逐字节 / 禁用构造 / `else` 支 32 B 与容量')
    print('=' * 124)
    bad = 0
    total = 0
    print('  %-34s %9s %5s %34s %s' % ('file', 'bytes', 'CRLF', 'md5', 'vs %s' % PAR))
    for rel in UPL:
        raw = rdb(ppath(PKG, rel))
        praw = rdb(ppath(PAR, rel))
        crlf = raw.count(b'\r\n')
        total += len(raw)
        same = (raw == praw)
        if crlf != 0:
            bad += 1
        print('  %-34s %9d %5d %34s %s' % (rel, len(raw), crlf, md5b(raw),
                                           'IDENTICAL' if same else 'CHANGED (+%d B)' % (len(raw) - len(praw))))
    print('  %-34s %9d   (CAP=%d, 余量 %d)' % ('合计', total, CAP, CAP - total))
    if total >= CAP:
        bad += 1
        print('  !!! 4 文件超 390 KB')
    # 两个 tiling 头必须逐字节继承
    for rel in ('op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
        if rdb(ppath(PKG, rel)) != rdb(ppath(PAR, rel)):
            bad += 1
            print('  !!! %s 与父包不逐字节相同' % rel)
    # 禁用构造计数不新增
    print('')
    print('  禁用构造/红线（计数必须与父包一致）：')
    for rel in (KERN, HOST):
        new = io.open(ppath(PKG, rel), encoding='utf-8', newline='').read()
        old = io.open(ppath(PAR, rel), encoding='utf-8', newline='').read()
        for nm, pat in FORBID:
            cn = len(re.findall(pat, new))
            co = len(re.findall(pat, old))
            flag = '' if cn == co else '  <<< 新增！'
            if cn != co:
                bad += 1
            print('    %-26s %-10s new=%d 父=%d%s' % (rel, nm, cn, co, flag))
    host = io.open(ppath(PKG, HOST), encoding='utf-8', newline='').read()
    for pat, want in ((r'currentWorkspace\[0\]\s*=\s*0;', 'workspace=0'),):
        okw = re.search(pat, host) is not None
        print('    %-26s %-10s %s' % (HOST, want, 'OK' if okw else 'MISSING <<<'))
        if not okw:
            bad += 1
    kt = io.open(ppath(PKG, KERN), encoding='utf-8', newline='').read()
    kp = io.open(ppath(PAR, KERN), encoding='utf-8', newline='').read()
    for nm, a, b in (('noinline', 'noinline', 'noinline'),):
        print('    %-26s %-10s new=%d 父=%d' % (KERN, nm, kt.count(a), kp.count(b)))
    # 记号
    print('')
    print('  改动落点记号（16 条必须全在）：')
    miss = 0
    for which, mark in MARKS:
        txt = kt if which == 'kernel' else host
        n = txt.count(mark)
        if n < 1:
            miss += 1
        print('    %-6s L%-5s %s' % (which, (txt[:txt.find(mark)].count('\n') + 1) if n else '-',
                                    ('OK  ' + mark.strip()[:88]) if n else ('MISSING <<< ' + mark[:88])))
    if miss:
        bad += 1
    # ---- `else` 支（8 行 bulk DMA）的解析式审计 ----
    print('')
    print('  ④ `else` 支审计：GM 基址 = r0*C*4 B、长 = hRow*C*4 B、UB = hblk[oPX, oPX+32768)')
    print('     hStg8 = (8*C <= 8192) ⇒ hRow=8/1 批；否则 hRow=4/2 批（hSub）')
    PX, HB, ODD3 = 46080, 8 * 1024 * 4, 78848
    print('     %-6s %-6s %-8s %-11s %-11s %-11s %s' % ('C', 'hRow', '8C<=8192', 'base%32', 'len%32', 'UBrng*4', 'UB 上界'))
    okelse = True
    for C in (64, 144, 256, 576, 1000, 1024, 1728):
        hStg8 = (8 * C) <= (8 * 1024)
        hRow = 8 if hStg8 else 4
        base_ok = all((r0 * C * 4) % 32 == 0 for r0 in (0, 4, 8, 16, 24, 32, 36))
        len_ok = (hRow * C * 4) % 32 == 0
        ub = hRow * C
        fits = (ub <= 8192) and (PX + HB <= ODD3)
        okelse = okelse and base_ok and len_ok and fits
        print('     %-6d %-6d %-8s %-11s %-11s %-11s %s'
              % (C, hRow, 'yes' if hStg8 else 'no', 'OK' if base_ok else 'BAD <<<',
                 'OK' if len_ok else 'BAD <<<', ub, 'OK' if fits else 'BAD <<<'))
    # 末块正好收在 40*C
    for C in (64, 144, 256, 576, 1000, 1024, 1728):
        assert (32 + 8) * C == 40 * C
    print('     末块 r0=32 ⇒ 读 [32C, 40C) 正好收尾；hblk 窗口 [%d, %d) ⊆ [oPX, oDD=%d)（DD=3 最紧）'
          % (PX, PX + HB, ODD3))
    print('     ⇒ C 恒为 8 的倍数 ⇒ C*4 恒为 32 的倍数 ⇒ base/len 与 r0 无关地全部 32 B 合法；')
    print('       C<=1024 走 8 行（8C<=8192），C=1728 走 4 行（4C=6912<=8192）⇒ UB 不越界。')
    if not okelse:
        bad += 1
    print('')
    print('  ⇒ 静态门：%s' % ('PASS' if bad == 0 else 'FAIL(%d)' % bad))
    return bad == 0


# ------------------------------------------------------------------ 驱动改造 --
#   ① 加 `g_pb2`（id>=16 的累加器）汇总，用来读探针 17/18；
#   ② 加**朴素 golden**（题面 first-K 扫描序）：对 f32 且非 base 跑，逐字节比 o0/o1；
#   ③ 加 `nfilled/gtail`：未进 CSR 的形必须一个槽都没写（全 -999）。
DRV_PATCH = [
    # [v2193] 尾守卫从 16 槽加到 64 槽：`o0p` 要上对齐到 64 B，最多吃掉 7 槽，
    #         16 槽不够 ⇒ `gtail` 会读到缓冲区外的垃圾（不是内核越界）。
    ('    std::vector<int64_t> out((size_t)(2 * E) + 16, (int64_t)-999);',
     '    std::vector<int64_t> out((size_t)(2 * E) + 64, (int64_t)-999);'),
    ('static long long g_pbT[40 * 16];',
     'static long long g_pbT[40 * 16];\nstatic long long g_pb2T[40 * 8];'),
    ('            for (int i = 0; i < 16; ++i) { g_pbT[t * 16 + i] = g_pb[i]; }',
     '            for (int i = 0; i < 16; ++i) { g_pbT[t * 16 + i] = g_pb[i]; }\n'
     '            for (int i = 0; i < 8; ++i) { g_pb2T[t * 8 + i] = g_pb2[i]; }'),
    ('    long long nqsum = 0, PB[16] = {0}, REG[8][16];',
     '    long long nqsum = 0, PB[16] = {0}, PB2[8] = {0}, REG[8][16];'),
    ('        for (int i = 0; i < 16; ++i) { PB[i] += g_pbT[t * 16 + i]; }',
     '        for (int i = 0; i < 16; ++i) { PB[i] += g_pbT[t * 16 + i]; }\n'
     '        for (int i = 0; i < 8; ++i) { PB2[i] += g_pb2T[t * 8 + i]; }'),
    ('    for (int t = 0; t < 40; ++t) { ths[t].join(); }',
     '''    for (int t = 0; t < 40; ++t) { ths[t].join(); }
    // ===== [v2193] 朴素 golden：题面 first-K（扫描序）+ 空槽 (-1,-1) =====
    int gdiff = -1, gtail = 0, nfilled = 0;
    for (size_t i2 = 0; i2 < (size_t)(2 * E); ++i2) { if (o0p[i2] != (int64_t)-999) { ++nfilled; } }
    for (int i2 = 0; i2 < 16; ++i2) { if (o0p[(size_t)(2 * E) + (size_t)i2] != (int64_t)-999) { ++gtail; } }
    if (!f16 && std::strstr(dumpp, "base") == NULL) {
        std::vector<int64_t> gold((size_t)(2 * E), (int64_t)-1);
        const float r2g = rr * rr;
        for (int64_t q = 0; q < m; ++q) {
            const float qx = fy[(size_t)(q * dd + 0)];
            const float qy = fy[(size_t)(q * dd + 1)];
            const float qz = (dd == 3) ? fy[(size_t)(q * dd + 2)] : 0.0f;
            int64_t *gi = gold.data() + (size_t)(q * k);
            int64_t *gj = gold.data() + (size_t)E + (size_t)(q * k);
            int64_t cnt = 0;
            for (int64_t j = 0; j < n && cnt < k; ++j) {
                if (ign && j == q) { continue; }
                const float dx = fx[(size_t)(j * dd + 0)] - qx;
                const float dy = fx[(size_t)(j * dd + 1)] - qy;
                float d2 = dx * dx + dy * dy;
                if (dd == 3) { const float dz = fx[(size_t)(j * dd + 2)] - qz; d2 += dz * dz; }
                if (d2 <= r2g) { gi[cnt] = q; gj[cnt] = j; ++cnt; }
            }
        }
        gdiff = 0;
        for (size_t i2 = 0; i2 < (size_t)(2 * E); ++i2) { if (o0p[i2] != gold[i2]) { ++gdiff; } }
    }'''),
    ('    for (int i = 0; i < 16; ++i) { std::printf(" %s=%lld", NM[i], PB[i]); }',
     '    for (int i = 0; i < 16; ++i) { std::printf(" %s=%lld", NM[i], PB[i]); }\n'
     '    std::printf(" shHist=%lld elseN=%lld gdiff=%d gtail=%d filled=%d t0=%lld t1=%lld",\n'
     '                PB2[1], PB2[2], gdiff, gtail, nfilled,\n'
     '                (long long)o0p[(size_t)(2 * E)], (long long)o0p[(size_t)(2 * E) + 1]);'),
]


def build_drv():
    d = V8.DRV
    for old, new in DRV_PATCH:
        c = d.count(old)
        assert c == 1, 'DRV patch count=%d: %s' % (c, old[:60])
        d = d.replace(old, new, 1)
    return d


V8.DRV = build_drv()

# name, n, m, d, k, r, ign, same, f16, kind
#   kind: csr  = **父包拒、本包必须进**（新开的臂）⇒ ok=40 / Σnq=m / shHist=0 / elseN=40 / golden 同
#         csr2 = 父包**本来就能进**（legacy kW 门 k∈[9,31]）⇒ 本包同形也必须 ok=40 且 golden 同
#         inert= 必须**不进** CSR（k%8==0 或 D=3 或 fp16 ⇒ kAny 不成立），一个槽都不许写
#         reg  = c3/c4/c5 回归，必须与父包逐字节相同
CASES = [
    # ---- ① 新开的臂：k<9（父包 legacy kW 门 k>=9 直接拒）----
    ('c6-k3-m52k',  6144, 52028, 2, 3, 0.126, 0, 0, 0, 'csr'),
    ('c6-k4',       6144, 20000, 2, 4, 0.126, 0, 0, 0, 'csr'),
    ('c6-k5',       6144, 20000, 2, 5, 0.126, 0, 0, 0, 'csr'),
    ('c6-k6',       6144, 20000, 2, 6, 0.126, 0, 0, 0, 'csr'),
    ('c6-k7',       6144, 20000, 2, 7, 0.126, 0, 0, 0, 'csr'),
    # k=1/2：kAny 的下界取 3 ⇒ 门就拒（见 NOTES §3「为什么 k>=3」）；两包都必须拒且不写槽
    ('c6-k1-cap',   4096, 20000, 2, 1, 0.126, 0, 0, 0, 'cap'),
    ('c6-k2-cap',   4096, 20000, 2, 2, 0.126, 0, 0, 0, 'cap'),
    # ---- ② 新开的臂：k>31（父包 legacy kW 门 k<=31 直接拒）----
    ('c6-k33',      6144, 20000, 2, 33, 0.126, 0, 0, 0, 'csr'),
    ('c6-k63',      6144, 20000, 2, 63, 0.126, 0, 0, 0, 'csr'),
    # ---- ③ n 三档 / m 三档（判题 c6 的 n<8192；m 取 8192/20000/52028）----
    ('c6-n4096-k5', 4096, 20000, 2, 5, 0.126, 0, 0, 0, 'csr'),
    ('c6-n7680-k5', 7680, 20000, 2, 5, 0.126, 0, 0, 0, 'csr'),
    ('c6-m8192-k5', 4096, 8192, 2, 5, 0.126, 0, 0, 0, 'csr'),
    ('c6-m8192-k5n6', 6144, 8192, 2, 5, 0.126, 0, 0, 0, 'csr'),
    ('c6-m8192-k5n7', 7680, 8192, 2, 5, 0.126, 0, 0, 0, 'csr'),
    ('c6-m52k-k5',  4096, 52028, 2, 5, 0.126, 0, 0, 0, 'csr'),
    # ---- ④ 父包本来就能进 CSR 的 kW 档（k∈[9,31]）：本包必须同语义 ----
    ('c6-n4096-k12', 4096, 20000, 2, 12, 0.126, 0, 0, 0, 'csr2'),
    ('c6-n7680-k20', 7680, 20000, 2, 20, 0.126, 0, 0, 0, 'csr2'),
    ('c6-m52k-k10', 6144, 52028, 2, 10, 0.126, 0, 0, 0, 'csr2'),
    ('c6-m52k-k30', 7680, 52028, 2, 30, 0.126, 0, 0, 0, 'csr2'),
    ('c6-m20k-k11', 4096, 20000, 2, 11, 0.126, 0, 0, 0, 'csr2'),
    # ---- ⑤ 反例：k%8==0（kW=false）或 kAny 的三条前提不成立 ⇒ 必须不进 CSR ----
    ('k8-inert',    4096, 8192, 2, 8, 0.126, 0, 0, 0, 'inert'),
    ('k16-inert',   6144, 8192, 2, 16, 0.126, 0, 0, 0, 'inert'),
    ('k16-m52k',    7680, 52028, 2, 16, 0.126, 0, 0, 0, 'inert'),
    ('k64-csr',     6144, 8192, 2, 64, 0.126, 0, 0, 0, 'reg'),   # kW=false ⇒ 走父包 !kW 老路，必须逐字节同
    ('k5-d3',       4096, 20000, 3, 5, 0.126, 0, 0, 0, 'inert'),
    ('k5-f16',      4096, 20000, 2, 5, 0.126, 0, 0, 1, 'inert'),
    ('k5-m511',     4096, 511, 2, 5, 0.126, 0, 0, 0, 'inert'),   # m<512 ⇒ kAny 也不放行
    ('k5-n8192p',   8200, 20000, 2, 5, 0.126, 0, 0, 0, 'inert'),  # n>8192 ⇒ kAny 不放行
    # ---- ⑥ 回归：c3 / c4 / c5 / c1 型（!kW）必须与父包逐字节相同 ----
    ('c3j-f16',     16384, 1252, 2, 64, 0.126, 0, 0, 1, 'reg'),
    ('c3-d3-f16',   32768, 2048, 3, 64, 0.126, 0, 0, 1, 'reg'),
    ('c4j-k32',     20480, 22272, 2, 32, 0.126, 1, 0, 0, 'reg'),
    ('c4j-f16',     20480, 22272, 2, 64, 0.126, 1, 0, 1, 'reg'),
    ('c5j-k64',     61440, 4095, 3, 64, 0.100, 0, 0, 0, 'reg'),
    ('c1j-k256',    15360, 8192, 2, 256, 0.126, 1, 1, 0, 'reg'),
]


def sec_ab(argv):
    print('')
    print('=' * 124)
    print('② bn=40（判题拓扑）+ 朴素 golden（first-K 扫描序）+ 探针 17/18（shHist / else 支）')
    print('=' * 124)
    want = [a for a in argv if not a.startswith('--')]
    cases = [c for c in CASES if not want or any(w in c[0] for w in want)]
    ex_new = V8.compose(ppath(PKG, KERN), 'new')
    ex_base = V8.compose(ppath(PAR, KERN), 'base')
    print('  编译完成：2 个 TU（%s）' % os.path.basename(OUTD))
    bad = 0
    ncsr = 0
    rows = []
    for c in cases:
        name, kind = c[0], c[9]
        dn = os.path.join(OUTD, 'ab.%s.%s.bin' % (PKG, name))
        db = os.path.join(OUTD, 'ab.base.%s.bin' % name)
        ra, ea = V8.run(ex_new, c, dn)
        rb, eb = V8.run(ex_base, c, db)
        if ra is None or rb is None:
            bad += 1
            print('  %-14s RUN FAIL new=%s base=%s' % (name, (ea or '')[:60], (eb or '')[:60]))
            continue
        ba, bb = rdb(dn), rdb(db)
        ident = (ba == bb)
        E = c[2] * c[4] * 8
        msgs = []
        if kind in ('csr', 'csr2'):
            ncsr += 1
            if ra['ok'] != 40:
                msgs.append('ok=%d≠40' % ra['ok'])
            if ra['nqsum'] != c[2]:
                msgs.append('Σnq=%d≠m' % ra['nqsum'])
            if ra['shHist'] != 0:
                msgs.append('shHist=%d≠0' % ra['shHist'])
            if ra['elseN'] != 40:
                msgs.append('elseN=%d≠40' % ra['elseN'])
            if ra['gdiff'] != 0:
                msgs.append('golden 差 %d 槽' % ra['gdiff'])
            if ra['gtail'] != 0:
                msgs.append('尾守卫被写 %d' % ra['gtail'])
            if ra['filled'] != 2 * c[2] * c[4]:
                msgs.append('filled=%d≠2mk' % ra['filled'])
            if kind == 'csr' and (rb['ok'] != 0 or rb['filled'] != 0):
                msgs.append('父包竟然进了 CSR（ok=%d filled=%d）' % (rb['ok'], rb['filled']))
            if kind == 'csr2' and rb['ok'] != 40:
                msgs.append('父包本应进 CSR（ok=%d）' % rb['ok'])
            if ra['Gsum'] % 40 or (ra['Csum'] % 40):
                msgs.append('G/C 40 核不一致（G=%d C=%d）' % (ra['Gsum'], ra['Csum']))
            if (ra['Csum'] // 40) < 256:
                msgs.append('C=%d < 256 ⇒ else 支不是这条' % (ra['Csum'] // 40))
        elif kind == 'inert':
            if ra['ok'] != 0 or rb['ok'] != 0:
                msgs.append('不该进 CSR（ok new=%d base=%d）' % (ra['ok'], rb['ok']))
            if ra['filled'] != 0 or rb['filled'] != 0:
                msgs.append('未进 CSR 却写了槽（filled new=%d base=%d）' % (ra['filled'], rb['filled']))
            if not ident:
                msgs.append('与父包不逐字节相同')
        elif kind == 'cap':
            # 门内但容量结构性装不下 ⇒ 必须 fail-closed（40 核一致），且与父包逐字节相同
            if ra['ok'] != 0 or rb['ok'] != 0:
                msgs.append('应当 fail-closed（ok new=%d base=%d）' % (ra['ok'], rb['ok']))
            if ra['filled'] != 0 or rb['filled'] != 0:
                msgs.append('fail-closed 却写了槽（filled new=%d base=%d）' % (ra['filled'], rb['filled']))
            if not ident:
                msgs.append('与父包不逐字节相同')
        else:
            if ra['ok'] != 40 or rb['ok'] != 40:
                msgs.append('ok new=%d base=%d' % (ra['ok'], rb['ok']))
            if not ident:
                msgs.append('与父包 DIFF')
            if ra['gdiff'] != -1 and ra['gdiff'] != 0:
                msgs.append('golden 差 %d 槽' % ra['gdiff'])
            if ra['shHist'] != 40:
                msgs.append('shHist=%d≠40（!kW 的 40 核分片被动了）' % ra['shHist'])
            if ra['elseN'] != 0:
                msgs.append('elseN=%d≠0' % ra['elseN'])
            if ra['filled'] != 2 * c[2] * c[4]:
                msgs.append('filled=%d≠2mk' % ra['filled'])
        if msgs:
            bad += 1
        rows.append((name, c, ra, rb, ident, msgs))
        print('  %-14s n=%-5d m=%-6d D=%d k=%-2d %s | ok=%-2d Σnq=%-6d shHist=%-2d elseN=%-2d '
              'G=%-2d C=%-4d gold=%-6d tail=[%d,%d] %s'
              % (name, c[1], c[2], c[3], c[4], 'f16' if c[8] else 'f32', ra['ok'], ra['nqsum'],
                 ra['shHist'], ra['elseN'], ra['Gsum'] // 40, ra['Csum'] // 40, ra['gdiff'],
                 ra['t0'], ra['t1'],
                 ('OK' if not msgs else 'FAIL <<< ' + '; '.join(msgs))))
        if kind in ('csr', 'csr2', 'inert', 'cap'):
            print('  %-14s 父包同形 ok=%d filled=%d gold=%d；两包 %d B %s'
                  % ('', rb['ok'], rb['filled'], rb['gdiff'], E,
                     'IDENTICAL' if ident else 'DIFF'))
        if kind == 'reg':
            print('  %-14s 父包同形 ok=%d shHist(父)=%d；两包输出 %d B %s'
                  % ('', rb['ok'], rb['shHist'], E, 'IDENTICAL' if ident else 'DIFF <<<'))
    print('')
    print('RESULT: %s   (%d 个用例，其中 csr %d；%d 个用例有断言失败)'
          % ('PASS' if bad == 0 else 'FAIL', len(rows), ncsr, bad))
    print('注：golden = 题面「按扫描序取前 K + 空槽 (-1,-1)」的朴素实现（f32）；')
    print('    f16 用例与反例只做「与父包逐字节相同」；任何 µs/收益一律 [UNVERIFIED]。')
    return bad == 0


def main():
    want = [a for a in sys.argv[1:] if a.startswith('--')] or ['--static', '--ab']
    allok = True
    if '--static' in want:
        allok &= sec_static()
    if '--ab' in want:
        allok &= sec_ab([a for a in sys.argv[1:] if not a.startswith('--')])
    print('')
    print('#' * 124)
    print('TOTAL: %s' % ('PASS' if allok else 'FAIL'))
    print('#' * 124)
    return 0 if allok else 1


if __name__ == '__main__':
    sys.exit(main())
