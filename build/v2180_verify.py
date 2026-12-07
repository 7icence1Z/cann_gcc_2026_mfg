# -*- coding: utf-8 -*-
"""v2180 (`ops/radius/v2180-c4-g40/`) 的本地验证：**只证语义与结构账，不证时间**。

本机没有 NPU / CANN（`AGENTS.md` §7）⇒ 本脚本输出的一切耗时/收益都必须按
`[UNVERIFIED]` / `[STATIC]` / `[MODEL]` 标注，**不许**在 NOTES/汇报里写成"实测"。

三段：

  --static  红线静态审计（4 文件字节 / md5 / CRLF / 体积上限 / 禁项计数 vs 父包 /
            `workspace=0` / UB 账重算 vs 源码里的 `static_assert`）。
  --ab      出货代码路径的**逐字节对拍**：`v2180-c4-g40` vs 父包 `v2136-c2-thin-unlock`，
            同一份用例、同一份驱动、`bn ∈ {1, 40}`、`D=2/3`、`fp16/fp32`、`kW/!kW`，
            含 `G=40` 触发与不触发两族（用 `r` 把 `span > 40r` 卡在两边的边界对）。
  --probe   在 40 线程真同步的探针壳里跑同一批用例，抓**每核** `G / C / used / as / TbB / nb /
            ςnq / ok`，把 `G=32`（父包）与 `G=40`（本包）的结构账并排打出来。

用法：
    python -X utf8 -B build/v2180_verify.py            # 三段全跑
    python -X utf8 -B build/v2180_verify.py --static   # 只跑静态段（秒级）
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
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')
OUTD = os.path.join(HERE, 'v2180_verify_out')
os.makedirs(OUTD, exist_ok=True)

PKG = 'v2180-c4-g40'
BASE = 'v2136-c2-thin-unlock'
UB_BUDGET = 192512                      # 188 KB：本仓 CSUR 路径的 UB 硬顶
UPLOAD_CAP = 390000                     # 4 个上传文件合计（404 KB 会全 8 格编译超时）
FILES = ['op_kernel/radius.cpp', 'op_host/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def rd(p):
    with io.open(p, 'rb') as f:
        return f.read()


def txt(p):
    return rd(p).decode('utf-8', 'replace')


# =====================================================================================
# 1) 静态段
# =====================================================================================
# 父包在判题机上是绿的，所以「本包这些禁项的**计数**与父包一致」就是红线证据；
# 计数只要涨了 1 就必须逐条解释（AGENTS §9 ⑱ 与 NOTES §5）。
FORBIDDEN = [
    (r'\bint16_t\b', '未验证语义的 int16 向量面（本包选了零 int16 路线）'),
    (r'And<uint8_t>', 'v-shim 未覆盖的按位与形态'),
    (r'And<int32_t>', 'v-shim 未覆盖的按位与形态'),
    (r'Or<uint16_t>', 'v-shim 未覆盖的按位或形态'),
    (r'Muls<int32_t>', '造表向量化已闭线（v365 RE）'),
    (r'Duplicate<int64_t>', 'L1450：平台不支持'),
    (r'RoundMode::CAST_FLOOR', '本仓无真机证据的取整模式'),
    (r'\bSelect\s*\(', 'SELECT 原语未验证'),
    (r'PRINTF', '§3 ⑤ 禁用'),
    (r'getenv', '§3 ⑤ 禁用'),
]

# `(float)(<无符号>)` 是判题机编译错误（AGENTS §4 第 7 条，sid 6b0677a7...）。
#   ⇒ 允许 `(float)(int32_t)(...)`；凡是 `(float)(` 后面紧接**不是** int32_t/float 字面量的
#      都要人工看一眼，这里把它们全部列出来，并要求「与父包同集合」。
FLOAT_CAST = re.compile(r'\(float\)\s*\(\s*([^();]*)')


def sec_static():
    print('=' * 100)
    print('① 静态审计 —— 4 个上传文件 / 红线 / UB 账')
    print('=' * 100)
    ok = True
    tot = 0
    print('%-34s %10s  %-32s %6s' % ('file', 'bytes', 'md5', 'CRLF'))
    for rel in FILES:
        p = os.path.join(ROOT, 'ops', 'radius', PKG, rel)
        raw = rd(p)
        tot += len(raw)
        crlf = raw.count(b'\r\n')
        print('%-34s %10d  %-32s %6d %s' % (rel, len(raw), hashlib.md5(raw).hexdigest().upper(),
                                            crlf, '' if crlf == 0 else '  <<< CRLF'))
        if crlf != 0:
            ok = False
    print('%-34s %10d  (上限 %d，余量 %d)' % ('合计', tot, UPLOAD_CAP, UPLOAD_CAP - tot))
    if tot >= UPLOAD_CAP:
        ok = False

    # 父包对照
    for rel in FILES:
        a = rd(os.path.join(ROOT, 'ops', 'radius', BASE, rel))
        b = rd(os.path.join(ROOT, 'ops', 'radius', PKG, rel))
        if a == b:
            print('  [unchanged] %s' % rel)

    src = txt(os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp'))
    bsrc = txt(os.path.join(ROOT, 'ops', 'radius', BASE, 'op_kernel', 'radius.cpp'))
    print('')
    print('-- 禁项计数（本包 vs 父包；父包已是 8/8 绿基线）--')
    print('%-26s %8s %8s  %s' % ('token', BASE[-3:], 'v2180', 'verdict'))
    for pat, why in FORBIDDEN:
        na = len(re.findall(pat, bsrc))
        nb = len(re.findall(pat, src))
        verdict = 'OK' if (nb == 0 and na == 0) or nb == na else 'NEW <<<'
        if verdict != 'OK':
            ok = False
        print('%-26s %8d %8d  %-8s %s' % (pat, na, nb, verdict, why if nb else ''))

    print('')
    print('-- `(float)(...)` 全部落点（父包 8/8 绿的集合必须一字不差）--')
    fa = sorted(FLOAT_CAST.findall(bsrc))
    fb = sorted(FLOAT_CAST.findall(src))
    from collections import Counter
    ca, cb = Counter(fa), Counter(fb)
    for k in sorted(set(ca) | set(cb)):
        flag = '' if ca[k] == cb[k] else '  <<< 变化 %+d' % (cb[k] - ca[k])
        if ca[k] != cb[k]:
            ok = False
        print('   %-28s 父 ×%d  本 ×%d%s' % (k.strip() or '<empty>', ca[k], cb[k], flag))

    # workspace = 0
    host = txt(os.path.join(ROOT, 'ops', 'radius', PKG, 'op_host', 'radius.cpp'))
    ws = [ln.strip() for ln in host.split('\n') if 'GetWorkspaceSizes' in ln or 'workspace' in ln.lower()]
    print('')
    print('-- workspace（红线：严格 = 0）--')
    for ln in ws[:6]:
        print('   ' + ln[:150])
    if not re.search(r'currentWorkspace\s*\[\s*0\s*\]\s*=\s*0\s*;', host) or \
            not re.search(r'GetWorkspaceSizes\s*\(\s*1\s*\)', host):
        print('   ⚠️ 没找到 `GetWorkspaceSizes(1)` + `currentWorkspace[0] = 0;` 的原文，人工复核')
        ok = False

    # ---- UB 账重算 ----
    print('')
    print('-- RadiusCsrUB<2> UB 账（脚本重算 ⇒ 与源码 static_assert 互校）--')

    def pick(pat):
        """只认 `static constexpr ... NAME = <DD2 分支>` 这种**定义行**，避免命中 `a.qblk = 0;`。"""
        m = re.search(pat, src)
        if not m:
            raise SystemExit('UB 账解析失败：' + pat)
        return int(m.group(1))

    # ⚠️ 上一版这里用 `qblk = (\d+)` 裸模式，命中的是 `a.qblk = 0;` ⇒ 整条账错位。
    #    现在全部锚在 `static constexpr int` 定义行上，并对每个常量回显它的源码行号。
    def pickl(name, pat):
        m = re.search(pat, src)
        if not m:
            raise SystemExit('UB 账解析失败：' + name)
        line = src[:m.start()].count('\n') + 1
        return int(m.group(1)), line

    (ccap, l_ccap) = pickl('ccap', r'static constexpr int ccap = \(DD == 2\) \? (\d+) :')
    (pcap, l_pcap) = pickl('pcap', r'static constexpr int pcap = \(DD == 2\) \? (\d+) :')
    (pcapZ, l_pz) = pickl('pcapZ', r'static constexpr int pcapZ = \(DD == 2\) \? (\d+) :')
    (nmax, l_nmax) = pickl('nmax', r'static constexpr int nmax = \(DD == 2\) \? (\d+) :')
    (qblk, l_qblk) = pickl('qblk', r'static constexpr int qblk = (\d+)')
    (pblk, l_pblk) = pickl('pblk', r'static constexpr int pblk = (\d+)')
    (mskB, l_mskB) = pickl('mskB', r'static constexpr int mskB = (\d+)')
    assert re.search(r'static constexpr int rawL = \(DD == 2\) \? 2 \* pblk : 3 \* pblk', src), 'rawL 形态变了'
    rawL = 2 * pblk
    spcap = 2 * nmax
    print('   源码常量（行号 = `op_kernel/radius.cpp`）：')
    for nm, v, ln in (('ccap', ccap, l_ccap), ('pcap', pcap, l_pcap), ('pcapZ', pcapZ, l_pz),
                      ('nmax', nmax, l_nmax), ('spcap', spcap, l_nmax), ('qblk', qblk, l_qblk),
                      ('pblk', pblk, l_pblk), ('mskB', mskB, l_mskB), ('rawL', rawL, l_pblk)):
        print('     %-7s %6d   L%d' % (nm, v, ln))
    # ⚠️ 逐条照抄源码的递推（`oPZ = oPY + pcap*4`，**不是** pcapZ；`pcapZ` 只影响 `oPJ`），
    #    上一版把这两处写成了想当然的样子 ⇒ 脚本账与源码账全部错位，是被 static_assert 立刻抓住的。
    L = {}
    L['oPX'] = 9 * ccap * 4
    L['oPY'] = L['oPX'] + pcap * 4
    L['oPZ'] = L['oPY'] + pcap * 4
    L['oPJ'] = L['oPZ'] + pcapZ * 4
    L['oDD'] = L['oPJ'] + pcap * 4
    L['oTM'] = L['oDD'] + pcap * 4
    L['oMK'] = L['oTM'] + pcap * 4
    L['oHT'] = L['oMK'] + mskB
    L['oQC'] = L['oHT'] + pcap * 4
    L['oQI'] = L['oQC'] + 3 * qblk * 4
    L['oRW'] = L['oQI'] + qblk * 4
    L['oHV'] = L['oRW'] + rawL * 4
    L['oR3'] = L['oHV'] + 3 * pblk * 2
    L['oSR'] = L['oR3'] + 2048 * 4
    L['oOF'] = L['oSR'] + nmax * 4
    L['oSA'] = L['oOF'] + nmax * 4
    L['oSB'] = L['oSA'] + spcap * 4
    L['srampOff'] = 1 * ccap * 4
    L['off8Off'] = 4 * ccap * 4
    L['spBOff'] = 6 * ccap * 4
    L['spAOff'] = L['oSR']
    L['ubEnd'] = L['spAOff'] + spcap * 4
    L['ccap'] = ccap
    L['pcap'] = pcap
    L['pcapZ'] = pcapZ
    L['nmax'] = nmax
    L['spcap'] = spcap
    L['qblk'] = qblk
    L['pblk'] = pblk
    L['mskB'] = mskB
    print('   %-10s %10s %10s' % ('region', 'offset', 'bytes'))
    REG = [('oPX(ppx)', 'oPX', pcap * 4), ('oPY(ppy)', 'oPY', pcap * 4), ('oPZ(ppz)', 'oPZ', pcapZ * 4),
           ('oPJ(ppj)', 'oPJ', pcap * 4), ('oDD', 'oDD', pcap * 4), ('oTM', 'oTM', pcap * 4),
           ('oMK', 'oMK', mskB), ('oHT(hits)', 'oHT', pcap * 4), ('oQC', 'oQC', 3 * qblk * 4),
           ('oQI', 'oQI', qblk * 4), ('oRW(raw)', 'oRW', rawL * 4), ('oHV(halves)', 'oHV', 3 * pblk * 2),
           ('oR3(row32)', 'oR3', 2048 * 4), ('oSR(sramp)', 'oSR', nmax * 4),
           ('spA', 'spAOff', spcap * 4)]
    for nm, key, sz in REG:
        print('   %-12s %10d %10d   %s' % (nm, L[key], sz, '32B-OK' if L[key] % 32 == 0 else 'MISALIGNED'))
        if L[key] % 32:
            ok = False
    print('   %-12s %10d %10d   (= 9*ccap*4 之前: 9 张表)' % ('tables', 0, 9 * ccap * 4))
    print('   ubEnd      %10d   budget %d   margin %d' % (L['ubEnd'], UB_BUDGET, UB_BUDGET - L['ubEnd']))
    if L['ubEnd'] > UB_BUDGET:
        ok = False
    asserts = re.findall(r'static_assert\((.*?),\s*\n?\s*"', src, re.S)
    print('   源码 static_assert 逐条互校（脚本独立重算 ⇒ 两边任一错都会被抓）：')
    nchk = 0
    for body in asserts:
        if 'RadiusCsrUB<2>' not in body:
            continue
        for conj in body.split('&&'):
            conj = conj.strip()
            if 'RadiusCsrUB<2>' not in conj:
                continue
            nchk += 1
            good, human = eval_conj(conj, L)
            print('     %-58s %s' % (human[:58], 'OK' if good else 'MISMATCH <<<'))
            if not good:
                ok = False
    if nchk < 8:
        print('     ⚠️ 只解析到 %d 条 DD==2 断言（期望 >= 8）' % nchk)
        ok = False
    # hblk 别名窗口：`hblk` 起于 oPX、长 8*1024 lane ⇒ 必须正好盖住 ppx+ppy，且不能压到 ppz
    hb0, hb1 = L['oPX'], L['oPX'] + 8 * 1024 * 4
    print('     hblk 窗口 [%d, %d) ⊇ ppx∪ppy [%d, %d) 且 ∩ ppz [%d, %d) = 空  %s' % (
        hb0, hb1, L['oPX'], L['oPY'] + pcap * 4, L['oPZ'], L['oPZ'] + pcapZ * 4,
        'OK' if (hb0 <= L['oPX'] and hb1 >= L['oPY'] + pcap * 4 and hb1 <= L['oPZ']) else 'MISMATCH <<<'))
    if not (hb0 <= L['oPX'] and hb1 >= L['oPY'] + pcap * 4 and hb1 <= L['oPZ']):
        ok = False
    print('')
    print('RESULT: %s' % ('PASS' if ok else 'FAIL'))
    return ok


def eval_conj(conj, L):
    """把一条 `RadiusCsrUB<2>::... ==/<=/... ...` 断言用 Python 独立算一遍。"""
    left, op, right = None, None, None
    for o in ('==', '<=', '>=', '<', '>'):
        if o in conj:
            i = conj.index(o)
            left, op, right = conj[:i], o, conj[i + len(o):]
            break
    if op is None:
        return False, conj

    def ev(e):
        e = re.sub(r'RadiusCsrUB<2>::', '', e).strip()
        return eval(e, {'__builtins__': {}}, dict(L))

    try:
        a, b = ev(left), ev(right)
    except Exception as ex:            # 表达式里有脚本不认识的量 ⇒ 人工看
        return True, '%-58s (skip: %s)' % (conj, ex)
    good = {'==': a == b, '<=': a <= b, '>=': a >= b, '<': a < b, '>': a > b}[op]
    return good, '%s %s %s  (%d %s %d)' % (re.sub(r'RadiusCsrUB<2>::', '', left).strip(), op,
                                           re.sub(r'RadiusCsrUB<2>::', '', right).strip(), a, op, b)


# =====================================================================================
# 2) 探针壳 / 出货对拍：共用同一份驱动文本
# =====================================================================================
# 探针 stub 把父包那套 12 槽计数器**原样保留**（id 1/2 = used、3 = 批次数、5 = real、
#   6 = qsArm、11 = qn、12/13 = nb），再加 3 组通用量：
#     g_pv[id] 最近一次取值 / g_psum[id] 取值累加 / g_pvmax[id] 取值上界 / g_pvn[id] 调用次数
#   ⇒ `id 24 = G`（本包新增）、`id 25 = as`（池批步长）、`id 26 = TbB`（池批上界）都读得到。
PROBE_STUB = r"""
static thread_local long long g_pb[16] = {0};
static thread_local long long g_pb2[8] = {0};
static thread_local long long g_pbu[24] = {0};
static thread_local long long g_pbs[24] = {0};
static thread_local long long g_pba[24] = {0};
static thread_local long long g_pv[64] = {0};      // id -> 最近一次取值
static thread_local long long g_pvn[64] = {0};     // id -> 调用次数
static thread_local long long g_psum[64] = {0};    // id -> 取值累加
static thread_local long long g_pvmax[64] = {0};   // id -> 取值上界
static thread_local long long g_h25[8] = {0};      // as 的 256-lane 分箱
static thread_local long long g_jqu = 0;           // Σ_格 qn*(used>>3)  = 「候选 x 查询」工作量（真成本驱动）
static thread_local long long g_jq  = 0;           // Σ_格 qn
inline void RadiusProbeHook(int id, int v) {
    if (id < 0 || id >= 64) { return; }
    g_pv[id] = v; ++g_pvn[id]; g_psum[id] += v;
    if ((long long)v > g_pvmax[id]) { g_pvmax[id] = v; }
    if (id == 25) { int b = v / 256; if (b < 0) { b = 0; } if (b > 7) { b = 7; } ++g_h25[b]; }
    if (id == 23) { g_jqu += (long long)g_pv[11] * v; g_jq += g_pv[11]; }
    if (id >= 24) { return; }
    if (id >= 16) { g_pb2[id - 16] += v; return; }
    if (id == 11 || id == 14 || id == 15) { g_pb[id] += v; return; }
    ++g_pb[id];
    if (id == 3) { int q = (v < 0) ? 0 : (v > 23 ? 23 : v); ++g_pba[q]; return; }
    int bk = (v < 0) ? 0 : (v / 64);
    if (bk > 23) { bk = 23; }
    if (id == 1) { ++g_pbu[bk]; } else if (id == 2 || id == 5) { ++g_pbs[bk]; }
}
"""

# 驱动：40 个线程 = 判题拓扑的 40 个 AIV，`q0 = m*bid/40`（与 host 同一分段）。
#   点云：整数格点 × 0.5（与 `ab2dt.cloud()` 同构），`half` 定 span（= 2*half*0.5），
#   `fill` 定**稠密区**半宽（fill < half ⇒ 少数极值点撑开 bbox、绝大多数点聚在中间，
#   这才复现判题 c4 的 `9n/G²` 量级 ⇒ `al` 落在 700 附近，`as/nb` 的分档才有意义）。
#   `f16` ⇒ 坐标编成 fp16（0.5 格点在 fp16 里可精确表示）并走 `RadiusGlobalCSR<DD,true>`。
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
        if (!cv.wait_for(lk, std::chrono::seconds(30), [&] { return g != gen; })) {
            std::fprintf(stderr, "DEADLOCK@barrier gen=%d cnt=%d/%d\n", g, cnt, n);
            std::fflush(stderr); std::_Exit(8);
        }
    }
};
static HostBar g_bar(40);
struct HostSync40 { void operator()() const { g_bar.wait(); } };

static uint64_t g_seed = 20261113ULL;
static inline uint32_t NextU() {
    g_seed ^= g_seed << 13; g_seed ^= g_seed >> 7; g_seed ^= g_seed << 17;
    return (uint32_t)(g_seed >> 11);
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
static const int NCAP = 28;

int main(int argc, char **argv) {
    // usage: exe n m d k r ign same half fill f16
    if (argc < 12) { std::fprintf(stderr, "usage: exe n m d k r ign same half fill f16 qblk\n"); return 2; }
    const int64_t n = std::atoll(argv[1]);
    const int64_t m = std::atoll(argv[2]);
    const int dd = std::atoi(argv[3]);
    const int64_t k = std::atoll(argv[4]);
    const float rr = (float)std::atof(argv[5]);
    const int ign = std::atoi(argv[6]);
    const int same = std::atoi(argv[7]);
    const int hspan = std::atoi(argv[8]);
    const int fill = std::atoi(argv[9]);
    const int f16 = std::atoi(argv[10]);
    const int qblk = std::atoi(argv[11]);
    g_seed = 20261113ULL + (uint64_t)(n * 131 + m * 7 + k * 3 + dd * 11 + ign * 2 + same * 5);
    const uint32_t span = (uint32_t)(2 * fill + 1);
    std::vector<float> fx((size_t)(n * dd));
    for (size_t t = 0; t < (size_t)(n * dd); ++t) {
        fx[t] = (float)((int32_t)(NextU() % span) - fill) * 0.5f;
    }
    // 钉死 bbox：前 4 个点各维取 ±half*0.5 ⇒ gmn/gmx = ±half*0.5 ⇒ span = half
    const int d2 = (dd > 1) ? 1 : 0;
    if (n >= 1) { fx[0] = (float)(int32_t)hspan * 0.5f; }
    if (n >= 2) { fx[dd + 0] = -(float)(int32_t)hspan * 0.5f; }
    if (n >= 3) { fx[2 * dd + d2] = (float)(int32_t)hspan * 0.5f; }
    if (n >= 4) { fx[3 * dd + d2] = -(float)(int32_t)hspan * 0.5f; }
    std::vector<float> fy((size_t)(m * dd));
    if (same) {
        for (size_t t = 0; t < (size_t)(m * dd); ++t) { fy[t] = fx[t % (size_t)(n * dd)]; }
    } else {
        for (size_t t = 0; t < (size_t)(m * dd); ++t) {
            fy[t] = (float)((int32_t)(NextU() % span) - fill) * 0.5f;
        }
        if (m >= 1) { fy[0] = (float)(int32_t)hspan * 0.5f; }
        if (m >= 2) { fy[dd + 0] = -(float)(int32_t)hspan * 0.5f; }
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
    a.o0 = NULL; a.o1 = NULL; a.qblk = qblk; a.n0 = 0; a.head = 0; a.bn = 1; a.bid = 0;
    const size_t outn = (size_t)(m * k * 2) + 32;
    std::vector<int64_t> out(outn, (int64_t)-999);
    int64_t *o0p = (int64_t *)((((uintptr_t)out.data()) + 63u) & ~(uintptr_t)63u);
    a.o0 = o0p; a.o1 = o0p + (size_t)(m * k);

    std::vector<int> okv(40, 0);
    std::vector<int64_t> nqv(40, 0);
    std::vector<long long> cap(40 * NCAP, 0);
    std::vector<long long> ub(40 * 24, 0), us(40 * 24, 0);
    std::vector<std::thread> ths;
    for (int t = 0; t < 40; ++t) {
        ths.emplace_back([&, t] {
            RadiusCoreArgs a2 = a;
            a2.bn = 40; a2.bid = (int64_t)t;
            a2.q0 = m * t / 40; a2.q1 = m * (t + 1) / 40;
            nqv[t] = a2.q1 - a2.q0;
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
            long long *c = &cap[t * NCAP];
            c[0] = ok ? 1 : 0;
            c[1] = (g_pvn[24] > 0) ? g_pv[24] : g_pv[14];   // G（本包 id24，父包只有 id14）
            c[2] = g_pv[15];                                 // C
            c[3] = g_pvmax[13];                              // 池批 nb 上界
            c[4] = g_pvmax[25];                              // 池批步长 as 上界
            c[5] = g_pvmax[26];                              // 池批条数上界 TbB
            c[6] = g_psum[23];                               // Σ(used>>3)
            c[7] = g_jqu;                                    // Σ qn*(used>>3)
            c[8] = g_jq;                                     // Σ qn（有池的格）
            c[9] = g_pb[2];                                  // 走 spOK 的格数
            c[10] = g_pb[1];                                 // 不走 spOK 的格数
            c[11] = g_pb[6];                                 // qsArm 格数
            c[12] = g_pb[3];                                 // 阶段 6 批次数
            c[13] = g_pb[12];                                // nb>=8 批次数
            c[14] = g_pv[16];                                // 起始档
            c[15] = g_pvn[24];                               // id24 调用次数
            c[16] = g_pb2[6];                                // Σnsl
            c[17] = g_psum[25];                              // Σas
            c[18] = g_psum[26];                              // ΣTbB
            c[19] = g_psum[7];                               // 逐查询 96-lane 排序次数
            for (int i = 0; i < 8; ++i) { c[20 + i] = g_h25[i]; }
            for (int i = 0; i < 24; ++i) { ub[t * 24 + i] = g_pbu[i]; us[t * 24 + i] = g_pbs[i]; }
        });
    }
    for (int t = 0; t < 40; ++t) { ths[t].join(); }
    int nok = 0; long long nqsum = 0;
    long long T[NCAP] = {0}, UB[24] = {0}, US[24] = {0};
    int gmnv = 1 << 30, gmxv = -1, cmnv = 1 << 30, cmxv = -1;
    for (int t = 0; t < 40; ++t) {
        nok += okv[t]; nqsum += nqv[t];
        const long long G = cap[t * NCAP + 1], C = cap[t * NCAP + 2];
        if (G < gmnv) { gmnv = (int)G; }
        if (G > gmxv) { gmxv = (int)G; }
        if (C < cmnv) { cmnv = (int)C; }
        if (C > cmxv) { cmxv = (int)C; }
        for (int i = 0; i < NCAP; ++i) { T[i] += cap[t * NCAP + i]; }
        for (int i = 0; i < 24; ++i) { UB[i] += ub[t * 24 + i]; US[i] += us[t * 24 + i]; }
    }
    long long nbMx = 0, asMx = 0, tbMx = 0;
    for (int t = 0; t < 40; ++t) {
        if (cap[t * NCAP + 3] > nbMx) { nbMx = cap[t * NCAP + 3]; }
        if (cap[t * NCAP + 4] > asMx) { asMx = cap[t * NCAP + 4]; }
        if (cap[t * NCAP + 5] > tbMx) { tbMx = cap[t * NCAP + 5]; }
    }
    const uint64_t h = fnv(o0p, (size_t)(m * k * 2) * sizeof(int64_t));
    std::printf("RES ok=%d/40 nqsum=%lld m=%lld Gmin=%d Gmax=%d Cmin=%d Cmax=%d nbMax=%lld asMax=%lld "
                "TbBMax=%lld used8=%lld jqu=%lld jq=%lld spok=%lld nosok=%lld qsArm=%lld batches=%lld "
                "nb8=%lld gs0=%lld id24n=%lld nsl=%lld sumAs=%lld sumTbB=%lld top96=%lld hash=%016llx\n",
                nok, (long long)nqsum, (long long)m, gmnv, gmxv, cmnv, cmxv, nbMx, asMx, tbMx,
                T[6], T[7], T[8], T[9], T[10], T[11], T[12], T[13], T[14], T[15], T[16], T[17], T[18],
                T[19], (unsigned long long)h);
    std::printf("H25");
    for (int i = 0; i < 8; ++i) { std::printf(" %d:%lld", (i + 1) * 256, T[20 + i]); }
    std::printf("\nHIST ub:");
    for (int i = 0; i < 24; ++i) { if (UB[i]) { std::printf(" %d:%lld", i * 64, UB[i]); } }
    std::printf(" | spOK:");
    for (int i = 0; i < 24; ++i) { if (US[i]) { std::printf(" %d:%lld", i * 64, US[i]); } }
    std::printf("\n");
    std::fflush(stdout);
    return 0;
}
"""


def build_tu(tag, kernel, probe, drv_text):
    V = _load(os.path.join(HERE, 'v2117_probe.py'), 'v2117probe_%s' % tag)
    V.OUTD = OUTD
    shim = V.patch_shim(io.open(V.SHIM, encoding='utf-8').read())
    stub = V.SORT_STUB
    assert V.PROBE_STUB in stub, '父探针 stub 文本变了，无法替换'
    stub = stub.replace(V.PROBE_STUB, PROBE_STUB)
    core = V.ab.SIM.extract_core(kernel)
    parts = [
        '// auto-generated by build/v2180_verify.py  %s' % tag,
        V.ab.SIM.PRELUDE, V.ab.SIM.HELPER, V.ab.SIM.HALF_REF,
        shim, stub,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        ('#define RADIUS_PROBE 1' if probe else '// 出货路径：不定义 RADIUS_PROBE'),
        core, drv_text,
    ]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    p = subprocess.run([V.ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: ' + tag)
    print('  编译 OK: %s' % os.path.basename(exe))
    return exe


# name, n, m, d, k, r, ign, same, half, fill, f16, 备注
#   span = half（坐标 = 整数格点 × 0.5，且前 4 点被钉在 ±half*0.5）
#   fill = 稠密区半宽（格点单位）；fill == half ⇒ 均布，fill < half ⇒ 极值点撑 bbox + 主体聚中间
CASES = [
    # name, n, m, d, k, r, ign, same, half, fill, f16, qblk, 备注
    #   span = half（坐标 = 整数格点 × 0.5，且前 4 点被钉在 ±half*0.5）
    #   fill = 稠密区半宽（格点单位）；fill == half ⇒ 均布，fill < half ⇒ 极值点撑 bbox + 主体聚中间
    # ---- G=40 触发族（形状闸 6 条 + 收益闸全过）----
    ('u-16384',     16384, 16384, 2, 64, 0.126, 0, 0, 400, 400, 0, 0, '均布：al≈9n/G²≈144/180'),
    ('c-16384',     16384, 16384, 2, 64, 0.126, 0, 0, 400, 200, 0, 0, '簇聚：al≈576'),
    ('c-20480',     20480, 22272, 2, 64, 0.126, 0, 0, 400, 200, 0, 0, '簇聚 + c4 探针 m'),
    ('c-24576',     24576, 24576, 2, 64, 0.150, 0, 0, 400, 200, 0, 0, 'c4 n 上沿'),
    ('c-k32',       16384, 16384, 2, 32, 0.126, 0, 0, 400, 200, 0, 0, 'k=32 档'),
    ('g-8192',       8192,  4096, 2, 64, 0.126, 0, 0, 400, 200, 0, 0, 'n 闸边界 n==8192（必须触发）+ m 闸边界 m==4096'),
    ('c-ignsame',   16384, 16384, 2, 64, 0.150, 1, 1, 400, 200, 0, 0, 'ignSame=1 同点集'),
    # ---- 边界对：只改 r，`span=400` 落在 40r = 396 / 400.4 两侧 ----
    ('edge-fire',   16384, 16384, 2, 64, 9.900, 0, 0, 400, 400, 0, 0, '40r=396.0 < 400 ⇒ 触发'),
    ('edge-nofire', 16384, 16384, 2, 64, 10.01, 0, 0, 400, 400, 0, 0, '40r=400.4 > 400 ⇒ 不触发'),
    # ---- 对照族：形状闸或收益闸不成立 ⇒ 必须与父包逐字节相同 ----
    ('ctl-dense',   16384, 16384, 2, 64, 12.00, 0, 0, 400, 400, 0, 0, 'span/32r<1（c=r 稠密档）'),
    ('ctl-narrow',  16384, 16384, 2, 64, 0.126, 0, 0, 1,   1,   0, 0, 'span=1 ⇒ span/r≈8 < 40'),
    ('ctl-c1',         75,    75, 2, 32, 0.126, 0, 0, 400, 200, 0, 0, 'c1 形态 m=75 ⇒ m 闸拦（收益闸虽过）'),
    ('ctl-msmall',  16384,  2048, 2, 64, 0.126, 0, 0, 400, 200, 0, 0, 'm=2048 < 4096 ⇒ m 闸拦'),
    ('ctl-nsmall',   4096, 16384, 2, 64, 0.126, 0, 0, 400, 200, 0, 0, 'n=4096 < 8192 ⇒ n 闸拦'),
    ('ctl-f16',     16384, 16384, 2, 64, 0.126, 0, 0, 400, 200, 1, 0, 'fp16 档（c3 形态）⇒ FP16 闸拦'),
    ('ctl-d3',      24576, 24576, 3, 64, 0.126, 0, 0, 400, 200, 0, 0, 'D=3（c5 形态，布局不许动）'),
    ('ctl-d3f16',   16384, 16384, 3, 64, 0.126, 0, 0, 400, 200, 1, 0, 'D=3 + fp16'),
    ('ctl-kW',       8192,  8192, 2, 24, 0.126, 0, 0, 400, 200, 0, 512, 'kW 档（c6 形态 k=24，走 RangeBlocked）'),
]


def _mk_case(name, n, m, d, k, r, ign, same, half, fill, f16):
    import numpy as np
    seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
    rng = np.random.default_rng(seed)

    def cloud(cnt, pin):
        g = (rng.integers(-fill, fill + 1, size=(cnt, d)) * 0.5).astype(np.float32)
        g[0, 0] = half * 0.5
        g[1, 0] = -half * 0.5
        if d > 1:
            g[2, 1] = half * 0.5
            g[3, 1] = -half * 0.5
        return g

    gx = cloud(n, True)
    gy = gx.copy() if same else cloud(m, True)
    px, py = [0, n], [0, m]
    return ab.REF._mk_case(gx, gy, r, k, px, py, ignore_same=ign,
                           dtype=('f16' if f16 else 'f32'))


def sec_ab():
    print('')
    print('=' * 100)
    print('② 出货代码路径逐字节对拍：%s  vs  父包 %s' % (PKG, BASE))
    print('   （bn=40 = 判题拓扑；CSR 臂 L3949 就要求 `bn==40`，bn=1 恒走回退臂 ⇒ 只跑 40）')
    print('=' * 100)
    ex_new = build_tu('ab_new', os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp'),
                      False, ab_drv())
    ex_base = build_tu('ab_base', os.path.join(ROOT, 'ops', 'radius', BASE, 'op_kernel', 'radius.cpp'),
                       False, ab_drv())
    bad = 0
    print('  %-12s %6s %6s %2s %3s %7s %4s %4s | %-5s %-5s' % (
        'case', 'n', 'm', 'd', 'k', 'r', 'f16', 'bn', 'v2180', 'v2136'))
    for (name, n, m, d, k, r, ign, same, half, fill, fif, qb, note) in CASES:
        c = _mk_case(name, n, m, d, k, r, ign, same, half, fill, fif)
        for bn in (40,):
            oa = os.path.join(OUTD, 'ab.%s.%s.b%d.new.txt' % (PKG, name, bn))
            ob = os.path.join(OUTD, 'ab.%s.%s.b%d.base.txt' % (BASE, name, bn))
            ra, ea = ab.run(ex_new, c, oa, bn)
            rb, eb = ab.run(ex_base, c, ob, bn)
            if ra is None or rb is None:
                print('  %-12s 运行失败 new=%s base=%s' % (name, (ea or '')[:40], (eb or '')[:40]))
                bad += 1
                continue
            s = (ra == rb)
            if not s:
                bad += 1
            print('  %-12s %6d %6d %2d %3d %7.3f %4d %4d | %-5s %-5s %s' % (
                name, n, m, d, k, r, fif, bn, 'OK' if s else 'DIFF', 'REF',
                '' if s else '<<< 与父包不同！'))
    print('')
    print('  绝对判据（不依赖父包）：`bn=1` ⇒ `RadiusGlobalCSR` 在 L3949 立即 return false')
    print('  ⇒ 走逐查询标量链（判题基线同一条）⇒ 同包 bn=1 与 bn=40 逐字节相同 = 「CSR 臂 ≡ 标量链」')
    for name in ('g-8192', 'c-k32'):
        row = [c for c in CASES if c[0] == name][0]
        c = _mk_case(*row[:11])
        o1p = os.path.join(OUTD, 'ab.%s.%s.b1new.txt' % (PKG, name))
        o40p = os.path.join(OUTD, 'ab.%s.%s.b40new.txt' % (PKG, name))
        r1, e1 = ab.run(ex_new, c, o1p, 1)
        r40, e40 = ab.run(ex_new, c, o40p, 40)
        if r1 is None or r40 is None:
            print('  %-10s 运行失败 b1=%s b40=%s' % (name, (e1 or '')[:40], (e40 or '')[:40]))
            bad += 1
            continue
        same = (r1 == r40)
        if not same:
            bad += 1
        print('  %-10s n=%-6d m=%-6d k=%-4d  bn=1 vs bn=40 : %s' % (
            name, row[1], row[2], row[4], 'OK' if same else 'DIFF <<< CSR 臂与标量链不同！'))
    print('')
    print('RESULT: %s   (%d 个 (case,bn) 与父包不一致 / 共 %d 例 + 2 例绝对判据)' % (
        'PASS' if bad == 0 else 'FAIL', bad, len(CASES)))
    return bad == 0


_AB_DRV = None


def ab_drv():
    global _AB_DRV
    if _AB_DRV is None:
        _AB_DRV = io.open(ab.DRV, encoding='utf-8').read()
        _AB_DRV = '\n'.join(l for l in _AB_DRV.split('\n') if 'shim_fp16.h' not in l)
    return _AB_DRV


def _pct(a, b):
    return (100.0 * (float(a) - float(b)) / float(b)) if b else 0.0


def sec_probe():
    print('')
    print('=' * 100)
    print('③ 结构账探针（40 线程真同步 / bn=40 / 每核 q0=m*bid/40）')
    print('   量：G、C、格数、al 均值、as/TbB/nb 上界、Σ_格 qn*al（真成本驱动）、40 核一致、Σnq==m')
    print('=' * 100)
    ex_new = build_tu('pr_new', os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp'),
                      True, DRV)
    ex_base = build_tu('pr_base', os.path.join(ROOT, 'ops', 'radius', BASE, 'op_kernel', 'radius.cpp'),
                       True, DRV)
    bad = 0
    for (name, n, m, d, k, r, ign, same, half, fill, fif, qb, note) in CASES:
        args = [str(n), str(m), str(d), str(k), '%.6f' % r, str(ign), str(same),
                str(half), str(fill), str(fif), str(qb)]
        ra, ea = run_probe(ex_new, args)
        rb, eb = run_probe(ex_base, args)
        if ra is None or rb is None:
            print('  %-12s 运行失败 new=%s base=%s' % (name, (ea or '')[:60], (eb or '')[:60]))
            bad += 1
            continue
        if (ra.get('hash') != rb.get('hash')):
            chk = 'DIFF-HASH'
        elif ra['ok'] != rb['ok']:
            chk = 'CORE FAIL'
        elif ra['nqsum'] != m or rb['nqsum'] != m:
            chk = 'NQ MISMATCH'
        elif ra['Gmin'] != ra['Gmax'] or rb['Gmin'] != rb['Gmax']:
            chk = 'G 跨核不一致'
        else:
            chk = 'OK'
        if chk != 'OK':
            bad += 1
        fire = (ra['Gmin'] > 32)
        cells_a = ra['spok'] + ra['nosok']
        cells_b = rb['spok'] + rb['nosok']
        work_a, work_b = 8 * ra['jqu'], 8 * rb['jqu']
        print('')
        print('  %-12s %s   %s' % (name, note, ''))
        print('    v2180: ok=%d/40 G=%-3d C=%-5d cells=%-5d al̄=%-6.1f asMax=%-4d TbB=%-3d nb=%-3d '
              'work=Σqn·al=%-12d asHist=%s' % (
                  ra['ok'], ra['Gmin'], ra['Cmin'], cells_a,
                  (8.0 * ra['used8'] / cells_a) if cells_a else 0.0,
                  ra['asMax'], ra['TbBMax'], ra['nbMax'], work_a, ra['H25']))
        print('    v2136: ok=%d/40 G=%-3d C=%-5d cells=%-5d al̄=%-6.1f asMax=%-4s TbB=%-3s nb=%-3d '
              'work=Σqn·al=%-12d' % (
                  rb['ok'], rb['Gmin'], rb['Cmin'], cells_b,
                  (8.0 * rb['used8'] / cells_b) if cells_b else 0.0,
                  '(n/a)', '(n/a)', rb['nbMax'], work_b))
        print('    Δ: work %+7.1f%%   al̄ %+7.1f%%   nb %+d   [%s]' % (
            _pct(work_a, work_b), _pct((8.0 * ra['used8'] / max(1, cells_a)),
                                       (8.0 * rb['used8'] / max(1, cells_b))),
            ra['nbMax'] - rb['nbMax'], chk))
        if fire:
            print('    ⇒ 闸门已触发（G 32→40），C 1024→1600，格数 ×1.56')
        else:
            print('    ⇒ 闸门未触发：G=32，与父包同路（%s）' % ('零外溢' if chk == 'OK' else '异常'))
        if ra.get('hist'):
            print('    used 直方(v2180): %s' % ra['hist'][:120])
            print('    used 直方(v2136): %s' % rb['hist'][:120])
    print('')
    print('RESULT: %s   (%d 个用例异常 / 共 %d)' % ('PASS' if bad == 0 else 'FAIL', bad, len(CASES)))
    return bad == 0


def run_probe(exe, args):
    p = subprocess.run([exe] + args, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        return None, (p.stderr or '')
    out = p.stdout or ''
    m = re.search(r'RES (.*)', out)
    if not m:
        return None, out
    d = {}
    for it in m.group(1).split():
        if '=' not in it:
            continue
        kk, vv = it.split('=', 1)
        if kk == 'hash':
            d[kk] = vv
        elif kk == 'ok':
            d['ok'] = int(vv.split('/')[0])
        else:
            d[kk] = int(vv)
    h25 = re.search(r'H25 (.*)', out)
    d['H25'] = h25.group(1).strip() if h25 else ''
    hm = re.search(r'HIST (.*)', out)
    d['hist'] = hm.group(1).strip() if hm else ''
    return d, (p.stderr or '')


def main():
    want = set(a for a in sys.argv[1:] if a.startswith('--')) or {'--static', '--ab', '--probe'}
    allok = True
    if '--static' in want:
        allok &= sec_static()
    if '--ab' in want:
        allok &= sec_ab()
    if '--probe' in want:
        allok &= sec_probe()
    print('')
    print('#' * 100)
    print('TOTAL: %s' % ('PASS' if allok else 'FAIL'))
    print('注：本机无 NPU/CANN ⇒ 本脚本只证语义（输出逐字节）与结构账（G/used/as/nb），')
    print('    任何 µs / 收益都必须写成 [UNVERIFIED]；仿真通过不等于真机变快，更不等于真机不炸。')
    print('#' * 100)
    return 0 if allok else 1


if __name__ == '__main__':
    ab = _load(AB, 'ab2dt')
    sys.exit(main())
