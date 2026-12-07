# -*- coding: utf-8 -*-
# =============================================================================
# v2188-c3-bulkarm 的本机门禁（**只证语义与结构账，不证时间**；本机无 NPU/CANN）
#
#   唯一变量：op_kernel/radius.cpp L4703（raw-LF 口径 = split('\n') 下标 4702）
#       删 `if (qsArm) { spOK = false; }`
#       加 2 行注释（保留 spOK：qsArm 只在 spOK 已经为 false 时兜底）
#
#   本脚本做四件事：
#     ① 静态：4 文件体积/CRLF/md5；3 个非 kernel 文件与父包逐字节相同；
#              kernel 与父包**只有一个 hunk（−1/+2）**；禁用构造计数不新增；
#     ② bn=40 全量 A/B：c3（多种 r / nhx 密度 / fp16+fp32 / D=2+D=3）、c4、c5、c6，
#              两包输出 2·M·K 个 int64 **逐字节相同**；
#     ③ 结构账：同一批用例上 spok/nosok/qsArm/qsArmOK/qsScalar/ubR/ubW 的变化；
#              c4 档**全部计数逐字相同**（qsWant 的 `!a.ignSame` 门把它彻底挡在分支外）；
#     ④ 每核 ok=40/40 且 Σqn == m（AGENTS §9 ⑳：bn=40 判题拓扑）。
#
#   仪器全部只读复用：build/research/2dtile/ab2dt.py（g++ 路径 / extract_core）、
#   build/v2117_probe.py（shim 与排序族桩）、build/v2148_anatomy.py（MYGLOB/HOOK/patch_shim）。
#   驱动是本脚本自带的：支持 fp16、40 线程真同步、落盘 o0/o1、打印结构账。
#
#   用法：
#     python -X utf8 -B build/v2188_verify.py              # static + ab 全跑
#     python -X utf8 -B build/v2188_verify.py --static
#     python -X utf8 -B build/v2188_verify.py --ab
#     python -X utf8 -B build/v2188_verify.py --ab c3 c4   # 只跑名字含子串的用例
# =============================================================================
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
PKG = 'v2188-c3-bulkarm'
BASE = 'v2136-c2-thin-unlock'
KERN = 'op_kernel/radius.cpp'
UPL = [KERN, 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']
CAP = 390000
OUTD = os.path.join(HERE, 'v2188_verify_out')
os.makedirs(OUTD, exist_ok=True)


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
ab = _load(AB, 'ab2dt')
A = _load(os.path.join(ROOT, 'build', 'v2148_anatomy.py'), 'v2148_anatomy')

NR = A.NR
NC = A.NC
CN = A.CN


def ppath(pkg, rel):
    return os.path.join(ROOT, 'ops', 'radius', pkg, rel)


def rd(p):
    return io.open(p, 'rb').read()


def md5b(b):
    return hashlib.md5(b).hexdigest()


# ---------------------------------------------------------------- 静态门 ----
OLD_LINE = '            if (qsArm) { spOK = false; }'
NEW_L1 = '            // [v2188] 保留 spOK：'
NEW_L2 = '            //         改为优先走整池排序 + 逐查询 bulk 压实，qsArm 仅在 spOK==false 时兜底。'
QSKEEP = '            const bool qsArm = qsWant && spCal && (spLeg96 != 0);'
FORBID = [('PRINTF(', r'PRINTF\s*\('), ('getenv', r'getenv'), ('exit(', r'\bexit\s*\(')]


def sec_static():
    print('=' * 118)
    print('① 静态门：4 文件体积 / CRLF / md5 / 父包逐字节 / 唯一 hunk / 禁用构造')
    print('=' * 118)
    bad = 0
    total = 0
    print('  %-34s %9s %5s %34s %s' % ('file', 'bytes', 'CRLF', 'md5', 'vs %s' % BASE))
    for rel in UPL:
        raw = rd(ppath(PKG, rel))
        braw = rd(ppath(BASE, rel))
        crlf = raw.count(b'\r\n')
        total += len(raw)
        same = (raw == braw)
        if crlf != 0:
            bad += 1
        if rel != KERN and not same:
            bad += 1
        print('  %-34s %9d %5d %34s %s' % (rel, len(raw), crlf, md5b(raw),
                                           'IDENTICAL' if same else ('DIFF' if rel == KERN else 'DIFF <<<')))
    print('  %-34s %9d      （上限 %d ⇒ 余 %d）' % ('合计', total, CAP, CAP - total))
    if total >= CAP:
        bad += 1
    if total >= CAP:
        print('  !!! 体积越界')

    # 唯一 hunk
    ta = io.open(ppath(BASE, KERN), encoding='utf-8', newline='').read().split('\n')
    tb = io.open(ppath(PKG, KERN), encoding='utf-8', newline='').read().split('\n')
    sm = difflib.SequenceMatcher(None, ta, tb, autojunk=False)
    ops = [o for o in sm.get_opcodes() if o[0] != 'equal']
    add = del_ = 0
    for tag, i1, i2, j1, j2 in ops:
        del_ += i2 - i1
        add += j2 - j1
    print('  kernel 行数 %d → %d ；hunk 数 %d ；−%d / +%d' % (len(ta), len(tb), len(ops), del_, add))
    ok_hunk = (len(ops) == 1 and ops[0][0] == 'replace' and ops[0][1] == 4702 and ops[0][2] == 4703
               and ops[0][3] == 4702 and ops[0][4] == 4704)
    if not ok_hunk:
        bad += 1
        print('  !!! hunk 不是唯一的 L4703（raw-LF）替换')
    else:
        old = ta[4702]
        print('  −  %s' % old)
        print('  +  %s' % tb[4702])
        print('  +  %s' % tb[4703])
        if not old.startswith(OLD_LINE) or not tb[4702].startswith(NEW_L1) or tb[4703] != NEW_L2:
            bad += 1
            print('  !!! 文本与预登记不一致')
        if len(tb[4702]) - len(tb[4702].rstrip()) or len(tb[4703]) - len(tb[4703].rstrip()):
            bad += 1
            print('  !!! 行尾有空白')
    # 关键守恒行必须在（qsArm 的判定式一字未动）
    if QSKEEP not in tb:
        bad += 1
        print('  !!! qsArm 判定式变了')
    else:
        print('  ✓ qsArm 判定式逐字保留（%s）' % QSKEEP.strip())

    # 禁用构造（只读，《3 提交面硬规则》⑤）
    print('  禁用构造计数（本包 / 父包）：')
    for nm, pat in FORBID:
        cn = len(re.findall(pat, '\n'.join(tb)))
        cb = len(re.findall(pat, '\n'.join(ta)))
        flag = 'OK' if cn <= cb else 'NEW!'
        if cn > cb:
            bad += 1
        print('    %-10s %4d / %4d  %s' % (nm, cn, cb, flag))

    # workspace=0（host 侧，逐字节继承）
    host = io.open(ppath(PKG, 'op_host/radius.cpp'), encoding='utf-8', newline='').read()
    ws = re.findall(r'currentWorkspace\[0\]\s*=\s*0', host)
    print('  workspace=0 字面量：%d 处（host 与父包逐字节相同 ⇒ 同一份）' % len(ws))
    if not ws:
        bad += 1

    print('')
    print('RESULT: %s   (静态：%d 项检查失败)' % ('PASS' if bad == 0 else 'FAIL', bad))
    return bad == 0


# ---------------------------------------------------------------- 驱动 ----
DRV = r"""
#include <cstdio>
#include <cstdlib>
#include <cstdint>
#include <cstring>
#include <cmath>
#include <thread>
#include <mutex>
#include <condition_variable>
#include <atomic>
#include <vector>

static std::atomic<int> g_stage[40];
static std::atomic<int> g_gen[40];
struct HostBar {
    std::mutex mu; std::condition_variable cv; int n; int cnt; int gen;
    explicit HostBar(int nn) : n(nn), cnt(0), gen(0) {}
    int genNow() { std::unique_lock<std::mutex> lk(mu); return gen; }
    void wait() {
        std::unique_lock<std::mutex> lk(mu);
        const int g = gen; ++cnt;
        if (cnt == n) { cnt = 0; ++gen; cv.notify_all(); return; }
        if (!cv.wait_for(lk, std::chrono::seconds(60), [&] { return g != gen; })) {
            std::fprintf(stderr, "DEADLOCK@barrier gen=%d cnt=%d/%d stage=", g, cnt, n);
            for (int i = 0; i < 40; ++i) { std::fprintf(stderr, "%d,", g_stage[i].load()); }
            std::fprintf(stderr, "\n"); std::fflush(stderr); std::_Exit(8);
        }
    }
};
static HostBar g_bar(40);
struct HostSync40 { void operator()() const { g_bar.wait(); } };

static long long g_regT[40 * 8 * 16];
static long long g_pbT[40 * 16];

static uint64_t g_seed = 20261113ULL;
static inline uint32_t NextU() {
    g_seed ^= g_seed << 13; g_seed ^= g_seed >> 7; g_seed ^= g_seed << 17;
    return (uint32_t)(g_seed >> 11);
}
static inline float NextF(float lo, float hi) {
    const float u = (float)(int32_t)(NextU() & 16777215u) / 16777216.0f;
    return lo + (hi - lo) * u;
}
static inline uint16_t f2h(float f) {
    uint32_t x; std::memcpy(&x, &f, 4);
    const uint32_t s = (x >> 16) & 0x8000u;
    const int32_t ex = (int32_t)((x >> 23) & 0xFFu);
    const uint32_t m = x & 0x7FFFFFu;
    if (ex == 0xFFu) { return (uint16_t)(s | 0x7C00u | (m ? 0x200u : 0u)); }
    int32_t e = ex - 127 + 15;
    if (e <= 0) { return (uint16_t)s; }
    if (e >= 31) { return (uint16_t)(s | 0x7C00u); }
    return (uint16_t)(s | ((uint32_t)e << 10) | (m >> 13));
}
static uint64_t fnv(const void *p, size_t nb) {
    const unsigned char *q = (const unsigned char *)p;
    uint64_t h = 1469598103934665603ULL;
    for (size_t i = 0; i < nb; ++i) { h ^= (uint64_t)q[i]; h *= 1099511628211ULL; }
    return h;
}

int main(int argc, char **argv) {
    // usage: exe n m d k r ign same f16 dump
    if (argc < 10) { std::fprintf(stderr, "usage: exe n m d k r ign same f16 dump\n"); return 2; }
    const int64_t n = std::atoll(argv[1]);
    const int64_t m = std::atoll(argv[2]);
    const int dd = std::atoi(argv[3]);
    const int64_t k = std::atoll(argv[4]);
    const float rr = (float)std::atof(argv[5]);
    const int ign = std::atoi(argv[6]);
    const int same = std::atoi(argv[7]);
    const int f16 = std::atoi(argv[8]);
    const char *dumpp = argv[9];
    g_seed = 20261113ULL + (uint64_t)(n * 131 + m * 7 + k * 3 + dd * 11 + ign * 2 + same * 5);
    std::vector<float> fx((size_t)(n * dd));
    for (int64_t i = 0; i < n * dd; ++i) { fx[(size_t)i] = NextF(-1.0f, 1.0f); }
    std::vector<float> fy((size_t)(m * dd));
    if (same) {
        for (int64_t i = 0; i < m * dd; ++i) { fy[(size_t)i] = fx[(size_t)(i % (n * dd))]; }
    } else {
        for (int64_t i = 0; i < m * dd; ++i) { fy[(size_t)i] = NextF(-1.0f, 1.0f); }
    }
    std::vector<::half> hx, hy;
    if (f16) {
        hx.resize((size_t)(n * dd));
        for (size_t t = 0; t < hx.size(); ++t) { hx[t].bits = f2h(fx[t]); }
        hy.resize((size_t)(m * dd));
        for (size_t t = 0; t < hy.size(); ++t) { hy[t].bits = f2h(fy[t]); }
    }
    std::vector<int64_t> segbuf(4, 0);
    RadiusCoreArgs a;
    a.m = m; a.k = k; a.by = 1; a.bx = 1; a.n = n; a.q0 = 0; a.q1 = m;
    a.r2 = rr * rr; a.r = rr; a.ignSame = (ign != 0);
    a.x = f16 ? (uint8_t *)hx.data() : (uint8_t *)fx.data();
    a.y = f16 ? (uint8_t *)hy.data() : (uint8_t *)fy.data();
    a.px = segbuf.data(); a.py = segbuf.data();
    a.seg = false; a.probe = false; a.bhead = false;
    a.o0 = NULL; a.o1 = NULL; a.qblk = 0; a.n0 = 0; a.head = 0; a.bn = 1; a.bid = 0;
    const size_t E = (size_t)(m * k);
    std::vector<int64_t> out((size_t)(2 * E) + 16, (int64_t)-999);
    int64_t *o0p = (int64_t *)((((uintptr_t)out.data()) + 63u) & ~(uintptr_t)63u);
    a.o0 = o0p; a.o1 = o0p + E;

    std::vector<int> okv(40, 0);
    std::vector<long long> nqv(40, 0);
    std::vector<std::thread> ths;
    for (int t = 0; t < 40; ++t) {
        ths.emplace_back([&, t] {
            RadiusCoreArgs a2 = a;
            a2.bn = 40; a2.bid = (int64_t)t;
            a2.q0 = m * t / 40; a2.q1 = m * (t + 1) / 40;
            nqv[t] = a2.q1 - a2.q0;
            for (int r = 0; r < 8; ++r) { for (int c = 0; c < 16; ++c) { g_reg[r][c] = 0; } }
            for (int o = 0; o < 16; ++o) { g_d[o] = 0; }
            bool ok = false;
            if (dd == 2) {
                if (f16) { ok = RadiusGlobalCSR<2, true>(a2, HostSync40{}); }
                else { ok = RadiusGlobalCSR<2, false>(a2, HostSync40{}); }
            } else {
                if (f16) { ok = RadiusGlobalCSR<3, true>(a2, HostSync40{}); }
                else { ok = RadiusGlobalCSR<3, false>(a2, HostSync40{}); }
            }
            okv[t] = ok ? 1 : 0;
            g_stage[t].store(ok ? 1 : 0);
            g_gen[t].store(g_bar.genNow());
            for (int r = 0; r < 8; ++r) {
                for (int c = 0; c < 16; ++c) { g_regT[(t * 8 + r) * 16 + c] = g_reg[r][c]; }
            }
            for (int i = 0; i < 16; ++i) { g_pbT[t * 16 + i] = g_pb[i]; }
        });
    }
    for (int t = 0; t < 40; ++t) { ths[t].join(); }

    int nok = 0;
    long long nqsum = 0, PB[16] = {0}, REG[8][16];
    for (int r = 0; r < 8; ++r) { for (int c = 0; c < 16; ++c) { REG[r][c] = 0; } }
    for (int t = 0; t < 40; ++t) {
        nok += okv[t]; nqsum += nqv[t];
        for (int i = 0; i < 16; ++i) { PB[i] += g_pbT[t * 16 + i]; }
        for (int r = 0; r < 8; ++r) {
            for (int c = 0; c < 16; ++c) { REG[r][c] += g_regT[(t * 8 + r) * 16 + c]; }
        }
    }
    long long ubR = 0, ubW = 0, gmR = 0, lane = 0, vecC = 0, bar = 0;
    for (int r = 0; r < 8; ++r) {
        ubR += REG[r][12]; ubW += REG[r][13]; gmR += REG[r][14];
        lane += REG[r][0]; vecC += REG[r][1]; bar += REG[r][7];
    }
    std::FILE *fp = std::fopen(dumpp, "wb");
    if (!fp) { std::fprintf(stderr, "open dump fail\n"); return 3; }
    std::fwrite(o0p, 8, (size_t)(2 * E), fp);
    std::fclose(fp);

    // id 表：1=nosok 2=spok 3=S6Σnb 4=qsScalar 5=real 6=qsArm 7=qsArmOK
    //        8=cidCache 9=cidRecalc 10=entry 11=Σqn 12=nb8 13=ΣnbMax 14=ΣG 15=ΣC
    const char *NM[16] = {"unused", "nosok", "spok", "s6nb", "qsScalar", "real", "qsArm", "qsArmOK",
                          "cidCache", "cidRecalc", "entry", "qn", "nb8", "nbMax", "Gsum", "Csum"};
    std::printf("RESULT ok=%d nqsum=%lld hash=%016llx", nok, nqsum, (unsigned long long)fnv(o0p, (size_t)(16 * E)));
    std::printf(" ubR=%lld ubW=%lld gmR=%lld lane=%lld vecC=%lld bar=%lld", ubR, ubW, gmR, lane, vecC, bar);
    for (int i = 0; i < 16; ++i) { std::printf(" %s=%lld", NM[i], PB[i]); }
    std::printf("\n");
    for (int r = 0; r < 8; ++r) {
        std::printf("REG%d", r);
        for (int c = 0; c < 16; ++c) { std::printf(" %lld", REG[r][c]); }
        std::printf("\n");
    }
    std::printf("\n");
    return 0;
}
"""


def compose(kernel, tag):
    """拼 TU：MYGLOB/HOOK/排序桩/驱动；驱动带 fp16 与落盘。"""
    shim = A.patch_shim(io.open(A.SHIM, encoding='utf-8').read())
    core = ab.SIM.extract_core(kernel)
    # 与 v2148 同一套 Cast 计数口径（只影响 UB 标量次数，不影响语义）
    core = A._sub1(core,
                   'for (int32_t k = 0; k < count; ++k) { dst.SetValue((uint32_t)k, (int64_t)src.GetValue((uint32_t)k)); }',
                   'for (int32_t k = 0; k < count; ++k) { dst.p[k] = (int64_t)src.p[k]; }', 'cast64')
    core = A._sub1(core,
                   'for (int32_t k = 0; k < count; ++k) { dst.SetValue((uint32_t)k, (int32_t)src.GetValue((uint32_t)k)); }',
                   'for (int32_t k = 0; k < count; ++k) { dst.p[k] = (int32_t)src.p[k]; }', 'cast32')
    parts = [
        '// auto-generated by build/v2188_verify.py  %s' % tag,
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        A.MYGLOB, shim, A.SORT_ONLY, A.HOOK,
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
    for it in m.group(1).split():
        if '=' not in it:
            continue
        kk, vv = it.split('=', 1)
        kv[kk] = vv if kk == 'hash' else int(vv)
    reg = [[0] * NC for _ in range(NR)]
    for ln in p.stdout.split('\n'):
        if ln.startswith('REG') and ln[3:4].isdigit():
            reg[int(ln[3])] = [int(x) for x in ln.split()[1:]]
    kv['reg'] = reg
    return kv, (p.stderr or '')


CASES = [
    # name, n, m, d, k, r, ign, same, f16
    # ---- c3 档：判题形状 n=16384 / m=1252 / k=64 / D=2。fp16 才进 f16s 自适应网格 G=16 ⇒
    #      al64≈576 ∈ [512,1024]，qn≈4.9<8 ⇒ qsWant 真成立（fp32 同形状 G=32、al64≈192 ⇒ 反例对照）
    ('c3j-f16',      16384, 1252, 2, 64, 0.126, 0, 0, 1),
    ('c3-f16-r04',   16384, 1252, 2, 64, 0.04, 0, 0, 1),
    ('c3-f16-r06',   16384, 1252, 2, 64, 0.06, 0, 0, 1),
    ('c3-f16-r08',   16384, 1252, 2, 64, 0.08, 0, 0, 1),
    ('c3-f16-r20',   16384, 1252, 2, 64, 0.20, 0, 0, 1),
    ('c3-f16-m512',  16384, 512, 2, 64, 0.126, 0, 0, 1),
    ('c3j-f32',      16384, 1252, 2, 64, 0.126, 0, 0, 0),
    ('c3-f32-r06',   16384, 1252, 2, 64, 0.06, 0, 0, 0),
    # ---- c3 档的 D=3 兄弟：G=10 写死 ⇒ 要靠 n 把邻域池抬进 [512,1024]
    ('c3-d3-f32',    32768, 2048, 3, 64, 0.126, 0, 0, 0),
    ('c3-d3-f16',    32768, 2048, 3, 64, 0.126, 0, 0, 1),
    ('c3-d3-r06',    32768, 2048, 3, 64, 0.06, 0, 0, 0),
    # ---- c4 档：ignSame=1 ⇒ qsWant 的 `!a.ignSame` 门恒假 ⇒ 本包必须零差异
    ('c4j-k32',      20480, 22272, 2, 32, 0.126, 1, 0, 0),
    ('c4j-k64',      20480, 22272, 2, 64, 0.126, 1, 0, 0),
    ('c4j-f16',      20480, 22272, 2, 64, 0.126, 1, 0, 1),
    ('c4-same',      16384, 16384, 2, 64, 0.150, 1, 1, 0),
    # ---- c5 档（D=3）。⚠️ `k=32` 的 c5 形状进不来（RF4068：`nqA·pSE + C 组` 装不进 `m·k·8` ⇒
    #      fail-closed），所以 c5 只做 k>=64；c5 判题形状正是 K>=64。
    ('c5j-k64',      61440, 4095, 3, 64, 0.100, 0, 0, 0),
    ('c5-f32-k64',   61440, 5120, 3, 64, 0.100, 0, 0, 0),
    ('c5-f16-k64',   61440, 5120, 3, 64, 0.100, 0, 0, 1),
    # ---- c6 档。⚠️ `kW = (k & 7) != 0`：k=24 是 8 的倍数 ⇒ kW=false ⇒ 落到 L3947 的 `k<32` 门被拒
    #      （RF3948）。真 c6 kW 档的 k 只能取 9..31 里**非 8 倍数**的值 ⇒ 这里用 k=20。
    ('c6-k32',       4096, 4096, 2, 32, 0.126, 0, 0, 0),
    ('c6-k20',       8192, 8192, 2, 20, 0.126, 0, 0, 0),
    ('c6-k20-n4k',   4096, 4096, 2, 20, 0.126, 0, 0, 0),
    ('c6-k32f16',    4096, 4096, 2, 32, 0.126, 0, 0, 1),
]

C4NAMES = ('c4j-k32', 'c4j-k64', 'c4j-f16', 'c4-same')
AB_KEYS = ('spok', 'nosok', 'qsArm', 'qsArmOK', 'qsScalar', 'real', 'ubR', 'ubW',
           'gmR', 'lane', 'vecC', 'bar', 'qn', 's6nb', 'nbMax')
TAB_KEYS = ('spok', 'nosok', 'qsArm', 'qsArmOK', 'qsScalar', 'ubR', 'ubW', 'lane', 'vecC', 'bar')


def sec_ab(argv):
    print('')
    print('=' * 118)
    print('② bn=40 全量 A/B（判题 ms 四格拓扑）+ 结构账')
    print('   仪器：40 线程真 SyncAll；逐查询分区 q0=m·bid/40；每包落盘 2·M·K 个 int64 逐字节比对')
    print('=' * 118)
    want = [a for a in argv if not a.startswith('--')]
    cases = [c for c in CASES if not want or any(w in c[0] for w in want)]
    ex_new = compose(ppath(PKG, KERN), 'new')
    ex_base = compose(ppath(BASE, KERN), 'base')
    print('  编译完成：2 个 TU（%s）' % os.path.basename(OUTD))
    bad = 0
    active = 0
    rows = []
    for c in cases:
        name = c[0]
        dn = os.path.join(OUTD, 'ab.%s.%s.bin' % (PKG, name))
        db = os.path.join(OUTD, 'ab.%s.%s.bin' % (BASE, name))
        ra, ea = run(ex_new, c, dn)
        rb, eb = run(ex_base, c, db)
        if ra is None or rb is None:
            bad += 1
            print('  %-12s RUN FAIL new=%s base=%s' % (name, (ea or '')[:50], (eb or '')[:50]))
            continue
        ba = rd(dn)
        bb = rd(db)
        ident = (ba == bb)
        exp = 2 * c[2] * c[4] * 8
        okc = (ra['ok'] == 40 and rb['ok'] == 40)
        nqok = (ra['qn'] == c[2] and rb['qn'] == c[2])
        nqsum_ok = (ra['nqsum'] == c[2] and rb['nqsum'] == c[2])
        g_ok = (ra['Gsum'] % 40 == 0 and ra['Gsum'] // 40 > 0)
        if not ident:
            bad += 1
        if not (okc and nqok and nqsum_ok and len(ba) == exp):
            bad += 1
        d = dict((k, ra[k] - rb[k]) for k in AB_KEYS)
        if d['spok'] or d['nosok'] or d['ubR'] or d['ubW']:
            active += 1
        rows.append((name, c, ra, rb, ident, okc, nqok, nqsum_ok, g_ok, d))
        print('  %-12s n=%-6d m=%-6d D=%d k=%-3d r=%.3f %s | %s  bytes=%-9d md5=%s | ok=%d/%d Σqn=%d | G=%d C=%d'
              % (name, c[1], c[2], c[3], c[4], c[5], 'f16' if c[8] else 'f32',
                 'IDENTICAL' if ident else 'DIFF <<<', len(ba), md5b(ba)[:12],
                 ra['ok'], rb['ok'], ra['qn'], ra['Gsum'] // 40, ra['Csum'] // 40))
        if not (okc and nqok and nqsum_ok):
            print('      !!! ok/Σqn 不合：ok new=%d base=%d；Σqn(int)=new %d base %d；nqsum %d'
                  % (ra['ok'], rb['ok'], ra['qn'], rb['qn'], ra['nqsum']))
        if not g_ok:
            print('      !!! G 不是 40 核一致（Gsum=%d）' % ra['Gsum'])

    # ---- 结构账明细 ----
    print('')
    print('  ③ 结构账（new − base；spok/nosok 是「格」数，qsArmOK/qsScalar 是「查询」数，'
          'ubR/ubW 是 40 核 UB 标量读写次数，lane/vecC 是向量 lane 与发射数）')
    hdr = ('  %-12s | %s' % ('case', ' '.join('%8s' % k for k in TAB_KEYS)))
    print(hdr)
    print('  ' + '-' * (len(hdr) - 2))
    for name, c, ra, rb, ident, okc, nqok, nqsum_ok, g_ok, d in rows:
        print('  %-12s | %s' % (name, ' '.join('%8d' % d[k] for k in TAB_KEYS)))
    print('  %-12s | %s' % ('合计', ' '.join('%8d' % sum(r[9][k] for r in rows) for k in TAB_KEYS)))

    # 逐 region 的 16 列原始读数存档（NOTES 引 region 5/6 用）
    csvp = os.path.join(OUTD, 'ab_reg.csv')
    with io.open(csvp, 'w', encoding='utf-8', newline='\n') as f:
        f.write('case,pkg,region,' + ','.join(CN) + '\n')
        for name, c, ra, rb, ident, okc, nqok, nqsum_ok, g_ok, d in rows:
            for pkg, r in ((PKG, ra), (BASE, rb)):
                for ri in range(NR):
                    f.write('%s,%s,%d,' % (name, pkg, ri) + ','.join(str(x) for x in r['reg'][ri]) + '\n')
    print('  （逐 region 原始读数：%s）' % os.path.basename(csvp))

    # ---- 断言 1：spok/nosok 守恒（本包的改动只是把「本来要排池」的格从 !spOK 挪回 spOK）----
    print('')
    for name, c, ra, rb, ident, okc, nqok, nqsum_ok, g_ok, d in rows:
        if d['spok'] != -d['nosok']:
            bad += 1
            print('  !!! %-12s spok/nosok 不守恒：Δspok=%d Δnosok=%d' % (name, d['spok'], d['nosok']))
        if d['qsArm'] != 0:
            bad += 1
            print('  !!! %-12s qsArm 格数变了（判定式不该动）：Δ=%d' % (name, d['qsArm']))
    print('  ✓ spok/nosok 逐用例守恒，qsArm 格数逐用例为 0 变化')

    # ---- 断言 2：c4 档全部计数逐字相同 ----
    print('')
    print('  ③b c4 档（ignSame=1 ⇒ qsWant≡false ⇒ 删掉的那行永不执行）逐字对账：')
    c4rows = [r for r in rows if r[0] in C4NAMES]
    c4bad = 0
    for name, c, ra, rb, ident, okc, nqok, nqsum_ok, g_ok, d in c4rows:
        diffs = [k for k in AB_KEYS if ra[k] != rb[k]]
        regdiff = sum(1 for r in range(NR) for cc in range(NC) if ra['reg'][r][cc] != rb['reg'][r][cc])
        if diffs or regdiff or not ident:
            c4bad += 1
            bad += 1
        print('    %-12s %s  16 列×8 region 差异格数=%d  hash=%s vs %s'
              % (name, 'ALL-EQUAL' if not diffs and not regdiff else ('DIFF %s' % diffs),
                 regdiff, ra['hash'], rb['hash']))
        if d['spok'] or d['nosok'] or d['qsArm']:
            c4bad += 1
            print('      !!! c4 档 spok/nosok/qsArm 不该变')
    print('    ⇒ %s' % ('c4 档全计数逐字相同' if c4bad == 0 else 'c4 档有差异 <<<'))
    if not c4rows:
        print('    （本次过滤没跑 c4 用例）')

    # ---- 断言 3：改动真的被执行到 ----
    print('')
    print('  ③c 覆盖率证据：本改动在 %d/%d 个用例上产生了结构账变化（Δspok>0 的用例）'
          % (active, len(rows)))
    hit = [r for r in rows if r[9]['spok'] > 0]
    for name, c, ra, rb, ident, okc, nqok, nqsum_ok, g_ok, d in hit:
        qs = rb['qsArmOK'] + rb['qsScalar']          # ← 用**父包**的查询分布（本包这条分支已不再执行）
        scal = (100.0 * rb['qsScalar'] / qs) if qs else 0.0
        print('    %-12s Δspok=%+5d  base: qsArmOK=%d qsScalar=%d (qsArm 格内 %5.1f%% 查询走标量插入排序)'
              % (name, d['spok'], rb['qsArmOK'], rb['qsScalar'], scal))

    print('')
    print('RESULT: %s   (%d 个用例，%d 个断言失败；改动生效 %d 个)'
          % ('PASS' if bad == 0 else 'FAIL', len(rows), bad, active))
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
    print('注：本机无 NPU/CANN ⇒ 本脚本只证「逐字节语义等价 + 结构账 + 每核 ok/Σqn」，')
    print('    任何 µs / 收益 / 62% 之类的时间或判题读数一律 [UNVERIFIED]。')
    print('#' * 118)
    return 0 if allok else 1


if __name__ == '__main__':
    sys.exit(main())
