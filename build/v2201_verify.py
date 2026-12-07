# -*- coding: utf-8 -*-
"""v2201-c6-pfx128 门禁：静态审计 + 语义 A/B + 判题拓扑（bn=20 / bn=40）插桩。

为什么不用常设门禁 `build/_suite_vec.py`：它拼 TU 时只用裸 `shim2dt.h`，而
`radius.cpp` 自 v2177 起用到 `HardEvent::MTE2_S` 与 `Sort32/MrgSort/MrgSortSrcList`
（裸 shim 里没有）⇒ **父包 `v2192` 现在也编不过**（本脚本 `--why-suite` 会现场复现）。
血统惯例（见 `ops/radius/v2192-ms-tail3del/NOTES.md` §4）是改用完整 shim
（`shim2dt.h` + `v2117_probe.SORT_STUB` + `v2148_anatomy.patch_shim`）自建 TU。

本门禁三件事：
  ① 静态：4 文件血统 / CRLF / 体积 / hunk 落点 / 禁用原语 / `noinline` / 屏障增量 /
     `mkbu[t*8]` 32 B 对齐审计（`B1=128` 被否的物证）；
  ② 语义（bn=1）：新包**向量列 == 新包标量列**（对我们这段改动的 golden 对拍），
     且**新包 == 父包 v2192**（零回归）；
  ③ 拓扑（bn=20 / bn=40）：逐核 `ok`、`Σnq`、`unwritten`、快路/慢路计数，
     并在同一拓扑下与父包逐字节对拍。

用法：
  python -X utf8 -B build/v2201_verify.py            # 全跑
  python -X utf8 -B build/v2201_verify.py --why-suite  # 复现「常设门禁为何编不过父包」
"""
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
NEW = 'v2201-c6-pfx128'
BASE = 'v2192-ms-tail3del'


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ab = _load(os.path.join(HERE, 'research', '2dtile', 'ab2dt.py'), 'ab2dt')
A = _load(os.path.join(HERE, 'v2148_anatomy.py'), 'v2148_anatomy')

OUTD = os.path.join(HERE, 'v2201_verify_out')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

KERNEL = {NEW: os.path.join(ROOT, 'ops', 'radius', NEW, 'op_kernel', 'radius.cpp'),
          BASE: os.path.join(ROOT, 'ops', 'radius', BASE, 'op_kernel', 'radius.cpp')}
PKGD = {p: os.path.join(ROOT, 'ops', 'radius', p) for p in (NEW, BASE)}
FILES = ['op_kernel/radius.cpp', 'op_host/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']

# ===================================================================== 插桩
VH_GLOB = r'''
// [v2201 门禁] 机制计数器（不进包，只在 TU 里）
static thread_local long long g_vh[16] = {0};
inline void VH(int id, long long v) { if (id >= 0 && id < 16) { g_vh[id] += v; } }
'''

VH_NM = {0: 'ub_entry', 1: 'ub_nq', 3: 'groups', 4: 'gn_sum', 5: 'fast',
         6: 'slow', 8: 'empty_core', 10: 'lp_main', 11: 'lp8', 12: 'lp4'}

# 两个包共有、逐字相同的锚点
SHARED = [
    ('    if (alN < 512u) { return false; }',
     '    if (alN < 512u) { return false; }\n'
     '    VH(0, 1); VH(1, (long long)nq);', 'vh_entry'),
    ('const int64_t gn = ((nq - gb) < GRP) ? (nq - gb) : GRP;',
     'const int64_t gn = ((nq - gb) < GRP) ? (nq - gb) : GRP;\n'
     '        VH(3, 1); VH(4, (long long)gn);', 'vh_grp'),
    ('            if (((fastMask >> (uint32_t)qq) & 1u) != 0u) { continue; }',
     '            if (((fastMask >> (uint32_t)qq) & 1u) != 0u) { VH(5, 1); continue; }\n'
     '            VH(6, 1);', 'vh_bypass'),
    ('    if (q1 <= q0) { return true; }',
     '    if (q1 <= q0) { VH(8, 1); return true; }', 'vh_empty'),
]
# 仅新包：批宽 16 / 8 / 4 三档循环各计一次
INSTR_NEW = SHARED + [
    ('        for (; qb + 16 <= gn; qb += 16) {',
     '        for (; qb + 16 <= gn; qb += 16) {\n            VH(10, 1);', 'vh_lp16'),
    ('        for (; qb + 8 <= gn; qb += 8) {',
     '        for (; qb + 8 <= gn; qb += 8) {\n            VH(11, 1);', 'vh_lp8'),
    ('        for (; qb + 4 <= gn; qb += 4) {',
     '        for (; qb + 4 <= gn; qb += 4) {\n            VH(12, 1);', 'vh_lp4'),
]
INSTR_BASE = SHARED + [
    ('        for (; qb + 8 <= gn; qb += 8) {',
     '        for (; qb + 8 <= gn; qb += 8) {\n            VH(10, 1);', 'vh_lp8'),
    ('        for (; qb + 4 <= gn; qb += 4) {',
     '        for (; qb + 4 <= gn; qb += 4) {\n            VH(12, 1);', 'vh_lp4'),
]

# ===================================================================== 驱动
DRV = r'''
// =====================================================================
// [v2201 门禁驱动] 单进程、按 `bid` 串行跑满 `bn` 个核的分区；每个核单独采计数器。
//   argv: <case.txt> <out.txt> <d> [bn] [qblk] [probe] [bhead]   （与 ab2dt 同形）
//   每个核的调用形状 = 真机 `Process()`：`RadiusRunRange<2,false,false,true>(a, q0,q1,0,ALL,0,ALL)`
//   驱动侧与前缀驱动**同形**（写守卫全开），故 A/B 只在被测段上不同。
// =====================================================================
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

struct V22Case {
    int64_t N = 0, M = 0, D = 2, K = 0;
    float r = 0.0f;
    bool ign = false, fp16 = false;
    std::vector<int64_t> px, py;
    std::vector<uint8_t> xbuf, ybuf;
};

static std::string v22_tok(FILE *f) {
    std::string s;
    int ch;
    while ((ch = fgetc(f)) != EOF && (ch == ' ' || ch == '\t' || ch == '\r' || ch == '\n')) {}
    while (ch != EOF && !(ch == ' ' || ch == '\t' || ch == '\r' || ch == '\n')) {
        s.push_back((char)ch);
        ch = fgetc(f);
    }
    return s;
}

static std::vector<uint8_t> v22_unhex(const std::string &h) {
    std::vector<uint8_t> v(h.size() / 2, 0);
    for (size_t i = 0; i < v.size(); ++i) {
        unsigned x = 0;
        sscanf(h.c_str() + 2 * i, "%2x", &x);
        v[i] = (uint8_t)x;
    }
    return v;
}

static const int64_t V22_SENT = 424242;
static int64_t g_vhT[64][16];
static long long g_lane0 = 0;
static int g_vhOK[64];
static int64_t g_nSent = 0;
static int g_fail = 0;

template <int DD, bool FP16>
static void v22_run(V22Case &c, std::vector<int64_t> &out, int64_t bn,
                    int64_t qblk, int64_t probe, int64_t bhead) {
    const int64_t E = c.M * c.K;
    const int64_t PAD = 64;
    // 对齐：`RadiusUbDirect` 入口查 `x` 32 B、`o0/o1` 64 B 对齐 ⇒ 缓冲区必须自己对齐后再取偏移，
    //   否则 gate 直接把整臂拒掉（本门禁第一版就踩了这个，`okall=0` 全是假阴性）。
    std::vector<uint8_t> axb(c.xbuf.size() + 128, 0);
    std::vector<uint8_t> ayb(c.ybuf.size() + 128, 0);
    std::vector<int64_t> apx(c.px.size() + 16, 0);
    std::vector<int64_t> apy(c.py.size() + 16, 0);
    std::vector<int64_t> rawv((size_t)(2 * E + 2 * PAD + 16), V22_SENT);
    __gm__ uint8_t *xp = (__gm__ uint8_t *)(((uintptr_t)axb.data() + 63u) & ~(uintptr_t)63u);
    __gm__ uint8_t *yp = (__gm__ uint8_t *)(((uintptr_t)ayb.data() + 63u) & ~(uintptr_t)63u);
    memcpy((void *)xp, c.xbuf.data(), c.xbuf.size());
    memcpy((void *)yp, c.ybuf.data(), c.ybuf.size());
    __gm__ int64_t *px = (__gm__ int64_t *)(((uintptr_t)apx.data() + 63u) & ~(uintptr_t)63u);
    __gm__ int64_t *py = (__gm__ int64_t *)(((uintptr_t)apy.data() + 63u) & ~(uintptr_t)63u);
    for (size_t i = 0; i < c.px.size(); ++i) { ((int64_t *)px)[i] = c.px[i]; }
    for (size_t i = 0; i < c.py.size(); ++i) { ((int64_t *)py)[i] = c.py[i]; }
    int64_t *base = (int64_t *)(((uintptr_t)rawv.data() + 63u) & ~(uintptr_t)63u);
    __gm__ int64_t *o0 = base + PAD;
    long long lane0 = g_reg[0][0];
    g_lane0 = lane0;
    (void)lane0;
    out.assign((size_t)(2 * E), V22_SENT);
    for (int64_t bid = 0; bid < bn && bid < 64; ++bid) {
        RadiusCoreArgs a;
        a.m = c.M;
        a.k = c.K;
        a.bx = (int64_t)c.px.size() - 1;
        a.by = (int64_t)c.py.size() - 1;
        a.n = c.N;
        a.bn = bn;
        a.bid = bid;
        a.q0 = c.M * bid / bn;
        a.q1 = c.M * (bid + 1) / bn;
        a.r = c.r;
        a.r2 = (c.r > 0.0f) ? (c.r * c.r) : 0.0f;
        a.ignSame = c.ign;
        a.seg = (a.bx > 1) || (a.by > 1);
        a.probe = (probe != 0);
        a.bhead = (bhead != 0);
        a.qblk = qblk;
        a.n0 = 0;
        a.head = 0;
        a.x = xp;
        a.y = yp;
        a.px = px;
        a.py = py;
        a.o0 = o0;
        a.o1 = o0 + E;
        for (int i = 0; i < 16; ++i) { g_vh[i] = 0; }
        RadiusRunRange<DD, FP16, false, true>(a, a.q0, a.q1, 0,
                                              0x7FFFFFFFFFFFFFFFLL, 0, 0x7FFFFFFFFFFFFFFFLL);
        for (int i = 0; i < 16; ++i) { g_vhT[bid][i] = g_vh[i]; }
        // 本核是否被 UB 直扫臂认领：入口门 + 空核口都算认领（`return true`）
        g_vhOK[bid] = ((g_vh[0] > 0) || (g_vh[8] > 0) || (a.q0 >= a.q1)) ? 1 : 0;
    }
    for (int64_t t = 0; t < PAD; ++t) {
        if (o0[-PAD + t] != V22_SENT || o0[2 * E + t] != V22_SENT) {
            fprintf(stderr, "CANARY 越界写 E=%lld\n", (long long)E);
            ++g_fail;
            break;
        }
    }
    for (int64_t t = 0; t < 2 * E; ++t) { out[(size_t)t] = o0[t]; }
    g_nSent = 0;
    for (int64_t t = 0; t < 2 * E; ++t) { if (out[(size_t)t] == V22_SENT) { ++g_nSent; } }
}

int main(int argc, char **argv) {
    if (argc < 4) {
        fprintf(stderr, "usage: %s <case.txt> <out.txt> <d> [bn] [qblk] [probe] [bhead]\n", argv[0]);
        return 2;
    }
    FILE *f = fopen(argv[1], "rb");
    if (!f) { fprintf(stderr, "打不开用例文件\n"); return 2; }
    std::vector<std::string> t;
    for (int i = 0; i < 9; ++i) {
        std::string tok = v22_tok(f);
        if (tok.empty()) { fprintf(stderr, "用例文件截断 @%d\n", i + 1); fclose(f); return 2; }
        t.push_back(tok);
    }
    V22Case c;
    c.N = atoll(t[0].c_str());
    c.M = atoll(t[1].c_str());
    c.D = atoll(t[2].c_str());
    c.K = atoll(t[3].c_str());
    c.ign = (atoll(t[4].c_str()) != 0);
    c.fp16 = (t[5] == "f16");
    c.r = (float)strtod(t[6].c_str(), nullptr);
    const int64_t bx = atoll(t[7].c_str());
    const int64_t by = atoll(t[8].c_str());
    c.px.resize((size_t)bx + 1);
    for (int64_t i = 0; i <= bx; ++i) { c.px[(size_t)i] = atoll(v22_tok(f).c_str()); }
    c.py.resize((size_t)by + 1);
    for (int64_t i = 0; i <= by; ++i) { c.py[(size_t)i] = atoll(v22_tok(f).c_str()); }
    c.xbuf = v22_unhex(v22_tok(f));
    c.ybuf = v22_unhex(v22_tok(f));
    fclose(f);
    const int64_t isz = c.fp16 ? 2 : 4;
    if ((int64_t)c.xbuf.size() != c.N * c.D * isz ||
        (int64_t)c.ybuf.size() != c.M * c.D * isz) {
        fprintf(stderr, "x/y 字节数不匹配\n");
        return 2;
    }
    int64_t bn = (argc > 4) ? atoll(argv[4]) : 1;
    int64_t qblk = (argc > 5) ? atoll(argv[5]) : 0;
    int64_t probe = (argc > 6) ? atoll(argv[6]) : 0;
    int64_t bhead = (argc > 7) ? atoll(argv[7]) : 0;
    if (bn < 1) { bn = 1; }
    if (bn > 64) { bn = 64; }
    AscendC::g_n_dc = 0; AscendC::g_n_get = 0; AscendC::g_n_set = 0; AscendC::g_n_vec = 0;
    AscendC::g_n_gath = 0; AscendC::g_n_dcc = 0; AscendC::g_n_sf = 0; AscendC::g_n_wait = 0;
    AscendC::g_n_get_gm = 0; AscendC::g_n_bar = 0;
    AscendC::g_wrm_calls[0] = AscendC::g_wrm_calls[1] = 0;
    AscendC::g_wrm_pos[0] = AscendC::g_wrm_pos[1] = 0;

    std::vector<int64_t> out;
    if (c.D == 3) {
        if (c.fp16) { v22_run<3, true>(c, out, bn, qblk, probe, bhead); }
        else        { v22_run<3, false>(c, out, bn, qblk, probe, bhead); }
    } else if (c.D == 2) {
        if (c.fp16) { v22_run<2, true>(c, out, bn, qblk, probe, bhead); }
        else        { v22_run<2, false>(c, out, bn, qblk, probe, bhead); }
    } else {
        fprintf(stderr, "不支持的 D=%lld\n", (long long)c.D);
        return 2;
    }
    const int64_t E = c.M * c.K;
    if ((int64_t)out.size() != 2 * E) { fprintf(stderr, "输出元素数错\n"); return 2; }

    long long V[16] = {0};
    int okAll = 1, okCnt = 0;
    long long nqDrv = 0;
    for (int64_t bid = 0; bid < bn; ++bid) {
        for (int i = 0; i < 16; ++i) { V[i] += g_vhT[bid][i]; }
        okCnt += g_vhOK[bid];
        if (!g_vhOK[bid]) { okAll = 0; }
        nqDrv += c.M * (bid + 1) / bn - c.M * bid / bn;
    }
    fprintf(stderr, "STAT okall=%d okcnt=%d bn=%lld nqdrv=%lld unwritten=%lld"
                    " ube=%lld ubnq=%lld grp=%lld gnsum=%lld fast=%lld slow=%lld"
                    " empty=%lld lpmain=%lld lp8=%lld lp4=%lld\n",
            okAll, okCnt, (long long)bn, nqDrv, (long long)g_nSent,
            V[0], V[1], V[3], V[4], V[5], V[6], V[8], V[10], V[11], V[12]);
    fprintf(stderr, "STAT vec=%lld gath=%lld bar=%lld lane=%lld\n",
            AscendC::g_n_vec, AscendC::g_n_gath, AscendC::g_n_bar, g_reg[0][0] - g_lane0);

    FILE *o = fopen(argv[2], "wb");
    if (!o) { fprintf(stderr, "打不开输出文件\n"); return 2; }
    fprintf(o, "%lld\n", (long long)E);
    for (int64_t i = 0; i < E; ++i) { fprintf(o, "%lld ", (long long)out[(size_t)i]); }
    fprintf(o, "\n");
    for (int64_t i = 0; i < E; ++i) { fprintf(o, "%lld ", (long long)out[(size_t)(E + i)]); }
    fprintf(o, "\n");
    fclose(o);
    return (g_fail == 0) ? 0 : 1;
}
'''


# ===================================================================== 拼 TU
def compose(pkg, tag, vec, ins):
    # 用 `A.SHIM`（v2098 桩，含 `MTE2_S`）而不是裸 `shim2dt.h`（缺 `MTE2_S`/排序族，
    # 那正是常设门禁 `_suite_vec.py` 在本血统上编不过的原因，见 --why-suite）。
    with io.open(A.SHIM, encoding='utf-8') as f:
        shim = A.patch_shim(f.read())
    core = ab.SIM.extract_core(KERNEL[pkg])
    for old, new, nm in ins:
        core = A._sub1(core, old, new, '%s/%s' % (tag, nm))
    # 与 v2188/v2192 同一套 Cast 口径（只影响 UB 标量次数，不影响语义）
    core = A._sub1(core,
                   'for (int32_t k = 0; k < count; ++k) { dst.SetValue((uint32_t)k, (int64_t)src.GetValue((uint32_t)k)); }',
                   'for (int32_t k = 0; k < count; ++k) { dst.p[k] = (int64_t)src.p[k]; }', tag + '/cast64')
    core = A._sub1(core,
                   'for (int32_t k = 0; k < count; ++k) { dst.SetValue((uint32_t)k, (int32_t)src.GetValue((uint32_t)k)); }',
                   'for (int32_t k = 0; k < count; ++k) { dst.p[k] = (int32_t)src.p[k]; }', tag + '/cast32')
    parts = [
        '// auto-generated by build/v2201_verify.py  %s' % tag,
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        A.MYGLOB, VH_GLOB, shim, A.SORT_ONLY,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// 标量列：不定义 RADIUS_HAVE_VEC',
        core, DRV,
    ]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('compile failed: ' + tag)
    print('  编译 OK: %s' % tag)
    return exe


def run(exe, c, out, bn):
    """薄封装 `ab.run`：argv 形状与本脚本驱动一致（第 3 个参数在本驱动里不读）。"""
    raw, err = ab.run(exe, c, out, bn)
    if raw is None:
        return None, None, err
    return raw, ab.parse_stat(err), err


def bits_eq(x, y):
    if x is None or y is None:
        return 'CRASH'
    if x == y:
        return 'OK'
    n = min(len(x), len(y))
    p = next((t for t in range(n) if x[t] != y[t]), n)
    return 'DIFF@%d (%d/%d B)' % (p, len(x), len(y))


# ===================================================================== ① 静态
PAR_MD5 = {
    'op_kernel/radius.cpp': '5322c8ba22d5aabc3f5ebc92d5e326d6',
    'op_host/radius.cpp': '3a9117f4cbec71b55c9dc38203abcd38',
    'op_kernel/radius_tiling.h': '1036a15004028cf2b3069319c56a7618',
    'op_kernel/tiling_key_radius.h': 'afada4ae46bf3485043760dd0bd40bde',
}
BANNED = ['And<uint8_t>', 'And<int32_t>', 'Or<uint16_t>', 'Muls<int32_t>',
          'Duplicate<int64_t>', 'Select(', 'RoundMode::CAST_FLOOR']


def md5f(p):
    return hashlib.md5(open(p, 'rb').read()).hexdigest()


def rd(p):
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        return f.read()


def sec_static():
    bad = []
    print('\n== ① 静态审计 ==')
    # 血统
    for rel in FILES:
        m = md5f(os.path.join(PKGD[BASE], rel))
        if m != PAR_MD5[rel]:
            bad.append('父包 %s md5 漂移 %s' % (rel, m))
    print('  父包 4 文件 md5：%s' % ('OK' if not bad else 'FAIL'))
    same = [rel for rel in FILES[1:] if md5f(os.path.join(PKGD[NEW], rel)) == PAR_MD5[rel]]
    print('  与父包逐字节相同的文件：%d/3（%s）' % (len(same), ', '.join(os.path.basename(x) for x in same)))
    if len(same) != 3:
        bad.append('非 kernel 文件被改动')

    # CRLF / 体积 / 控制字符
    tot = 0
    for rel in FILES:
        raw = open(os.path.join(PKGD[NEW], rel), 'rb').read()
        tot += len(raw)
        if b'\r' in raw:
            bad.append('%s 含 CR ×%d' % (rel, raw.count(b'\r')))
        txt = raw.decode('utf-8')
        ctl = [c for c in txt if ord(c) < 0x20 and c not in '\n\t']
        if ctl:
            bad.append('%s 含控制字符 ×%d' % (rel, len(ctl)))
    print('  4 文件合计 %d B（红线 390 000 B，余 %d B）' % (tot, 390000 - tot))
    if tot >= 390000:
        bad.append('体积越线')

    # hunk 审计
    a = rd(os.path.join(PKGD[BASE], 'op_kernel/radius.cpp')).split('\n')
    b = rd(os.path.join(PKGD[NEW], 'op_kernel/radius.cpp')).split('\n')
    import difflib
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    hk = [(t, i1 + 1, i2, j1 + 1, j2) for t, i1, i2, j1, j2 in sm.get_opcodes() if t != 'equal']
    out_of_range = [h for h in hk if not (3114 <= h[1] and h[2] <= 3179)]
    body = rd(KERNEL[NEW])
    fn_lo = next(i for i, l in enumerate(b, 1) if 'bool RadiusUbDirect(' in l)
    fn_hi = next(i for i, l in enumerate(b, 1) if 'for (int64_t qq = 0; qq < gn; ++qq)' in l)
    in_fn = all(fn_lo <= h[3] and h[4] <= fn_hi for h in hk)
    print('  kernel hunk：%d 个（父包 L%d..L%d），全部落在预扫段：%s'
          % (len(hk), 3114, 3179, not out_of_range))
    print('  `RadiusUbDirect` 在新包 L%d..L%d（预扫段前后各留慢路），hunk 全落在该函数内：%s'
          % (fn_lo, fn_hi, in_fn))
    if out_of_range or not in_fn:
        bad.append('hunk 越界 %s' % (out_of_range or hk))

    # 红线
    for s in BANNED:
        if s in body:
            bad.append('禁用原语 %s' % s)
    nl = body.count('__attribute__((noinline))')
    print('  禁用原语 %d 类：%s；`noinline` = %d（父包 5）'
          % (len(BANNED), '零' if not any(s in body for s in BANNED) else '有！', nl))
    if nl != 5:
        bad.append('noinline=%d' % nl)

    # workspace
    hostN = rd(os.path.join(PKGD[NEW], 'op_host/radius.cpp'))
    ws = re.findall(r'currentWorkspace\[0\]\s*=\s*(\d+);', hostN)
    print('  host `currentWorkspace[0] = %s`（严格 0）' % (', '.join(ws) or '缺失'))
    if ws != ['0']:
        bad.append('workspace 非 0')

    # 屏障增量（相对父包）
    btxt = rd(KERNEL[BASE])
    for k in ('PipeBarrier<PIPE_V>()', 'PipeBarrier<PIPE_ALL>()'):
        print('  %-24s 父包 %d → 新包 %d  (+%d)'
              % (k, btxt.count(k), body.count(k), body.count(k) - btxt.count(k)))
    if body.count('PipeBarrier<PIPE_V>()') - btxt.count('PipeBarrier<PIPE_V>()') != 6:
        bad.append('PIPE_V 增量不是 +6')
    if body.count('PipeBarrier<PIPE_ALL>()') - btxt.count('PipeBarrier<PIPE_ALL>()') != 1:
        bad.append('PIPE_ALL 增量不是 +1')

    # 32 B 对齐审计（B1=128 被否的物证）
    print('\n  -- 32 B 对齐审计（核心）--')
    print('     官方 `GatherMask`：自定义掩码 `src1Pattern` 的 **掩码 LocalTensor 起始地址需 32 B 对齐**')
    print('     `B1 = 128` ⇒ 每查询 128 bit = 16 B ⇒ `mkbu[t*4]` 偏移 = `t*16` ⇒ 奇数 `t` 仅 16 B 对齐 ⇒ ACL 507035')
    print('     ⇒ 否决 `B1=128`，取纯 `B1 = 256`：`mkbu[t*8]` 偏移 = `t*32` ⇒ **恒 32 B 对齐**')
    cnt = {
        'mkbu[(uint32_t)(t * 8)]': body.count('mkbu[(uint32_t)(t * 8)]'),
        'mkbu[(uint32_t)(t * 4)]': body.count('mkbu[(uint32_t)(t * 4)]'),
        't * 256u': body.count('t * 256u'),
        't * 512u': body.count('t * 512u'),
        'GatherMask 256u': body.count('true, 256u, {1, 1, 0, 0}'),
        'GatherMask 512u': body.count('true, 512u, {1, 1, 0, 0}'),
    }
    for k, v in cnt.items():
        print('     %-26s %d' % (k, v))
    if cnt['mkbu[(uint32_t)(t * 8)]'] != 3:
        bad.append('mkbu[t*8] 不是 3 处')
    if cnt['mkbu[(uint32_t)(t * 4)]'] != 0:
        bad.append('仍存在 mkbu[t*4]（16 B 对齐）')
    if cnt['t * 256u'] != 6:
        bad.append('t*256u 不是 6 处')
    # 掩码容量：16*256bit = 512 B = mkb8 全量；8*256bit=256 B；4*256bit=128 B
    print('     掩码用量：主 16×256 bit = 512 B = `mkb8` 全量；尾 8×256 = 256 B；尾 4×256 = 128 B ⇒ 不越界')
    print('     lane 用量：主 16×256 = 4096 = `d2b`/`ttb` 全量（零新增 UB）')

    print('\n  静态：%s（%d 项失败）' % ('PASS' if not bad else 'FAIL', len(bad)))
    for s in bad:
        print('    !!! ' + s)
    return not bad


# ===================================================================== 用例
def cases():
    """n / m / k / r 四条轴的可覆盖集合（DD=2、FP16=false、!seg、k%8!=0 为主线）。"""
    out = []

    def add(nm, n, m, k, r, half=400):
        out.append((nm, n, m, k, r, half))

    # ---- 轴 1：n（判题分箱边界 512 下界 / 8192 上界 / 非 512 整倍）
    for n in (512, 513, 1000, 2048, 4096, 7000, 8192):
        add('n%d' % n, n, 1024, 15, 68.0)
    # ---- 轴 2：m（含 m<8*bn 的病理格）
    for m in (40, 256, 1024, 4096):
        add('m%d' % m, 8192, m, 15, 68.0)
    # ---- 轴 3：k（1/3/5/7 奇数小档、15/17/23/31 中档、16 = 被 `(kk&7)==0` 门拒）
    for k in (1, 3, 5, 7, 15, 16, 17, 23, 31):
        add('k%d' % k, 4096, 1024, k, 68.0)
    # ---- 轴 3b：`qa` 的另一半（`nq` 不再是 8 的倍数，才会掉进 4 宽尾与逐查询慢路）
    #   `qa=4` ⇔ k≡2 (mod 4)：2 / 6 / 22 ⇒ 尾 4 宽真跑；`qa=2` ⇔ k≡4 (mod 8)：4 / 12
    for k in (2, 4, 6, 12, 22):
        add('k%d' % k, 4096, 1024, k, 68.0)
    # ---- 轴 4：密度（r=0 全空 / 稀疏 / 边界 / 稠密 / 饱和）+ k 大档
    for r, tag in ((0.0, 'r0'), (2.0, 'r2'), (20.0, 'r20'), (68.0, 'r68'),
                   (100.0, 'r100'), (400.0, 'r400')):
        add('%s-k23' % tag, 7000, 1024, 23, r)
    return out


# ===================================================================== ②③ 动态
def sec_dyn():
    bad = []
    print('\n== 编译 TU ==')
    exe_newA = compose(NEW, NEW + '_A', False, [])           # 新包 / 标量列（golden）
    exe_newB = compose(NEW, NEW + '_B', True, INSTR_NEW)     # 新包 / 向量列（被测）
    exe_baseB = compose(BASE, BASE + '_B', True, INSTR_BASE)  # 父包 / 向量列（回归基线）

    cs = cases()
    print('\n== ② 语义（bn=1）：新包向量列 vs 新包标量列 vs 父包向量列 ==')
    print('  %-14s %-22s %-22s' % ('case', '新包B == 新包A(golden)', '新包B == 父包B'))
    for (nm, n, m, k, r, half) in cs:
        _nm, c = ab.case_of(nm, n, m, 2, k, r, seed=20220101 + k * 7 + m % 97, half=half)
        oA = os.path.join(OUTD, '%s.%s.A.txt' % (NEW, nm))
        oB = os.path.join(OUTD, '%s.%s.B.txt' % (NEW, nm))
        oC = os.path.join(OUTD, '%s.%s.B.txt' % (BASE, nm))
        rA, sA, eA = run(exe_newA, c, oA, 1)
        rB, sB, eB = run(exe_newB, c, oB, 1)
        rC, sC, eC = run(exe_baseB, c, oC, 1)
        if rA is None or rB is None or rC is None:
            print('  %-14s 运行失败 A=%s B=%s C=%s' % (nm, eA[-120:], eB[-120:], eC[-120:]))
            bad.append('%s 运行失败' % nm)
            continue
        d1 = bits_eq(rA, rB)
        d2 = bits_eq(rB, rC)
        print('  %-14s %-22s %-22s' % (nm, d1, d2))
        if d1 != 'OK':
            bad.append('%s golden %s' % (nm, d1))
        if d2 != 'OK':
            bad.append('%s 回归 %s' % (nm, d2))

    # ---- ③ 判题拓扑
    print('\n== ③ 判题拓扑（bn=20 / bn=40）：逐核 ok / Σnq / 落盘覆盖 ==')
    for bn in (20, 40):
        print('\n-- bn=%d --' % bn)
        print('  %-12s %-9s %8s %8s %7s %7s %7s %8s  %-10s %-18s'
              % ('case', 'A==B', 'okall', 'Σnq', 'entry', 'fast', 'slow', 'unwrit',
                 'lp16/8/4', 'lane 父→新'))
        agg = [0, 0, 0, 0, 0, 0, 0]
        per = {}
        for (nm, n, m, k, r, half) in cs:
            _nm, c = ab.case_of(nm, n, m, 2, k, r, seed=20220101 + k * 7 + m % 97, half=half)
            oB = os.path.join(OUTD, '%s.%s.bn%d.txt' % (NEW, nm, bn))
            oC = os.path.join(OUTD, '%s.%s.bn%d.txt' % (BASE, nm, bn))
            rB, sB, eB = run(exe_newB, c, oB, bn)
            rC, sC, eC = run(exe_baseB, c, oC, bn)
            if rB is None or rC is None:
                print('  %-12s 运行失败 %s' % (nm, (eB or eC or '')[-140:]))
                bad.append('%s bn=%d 运行失败' % (nm, bn))
                continue
            d = bits_eq(rB, rC)
            okall = sB.get('okall', -1)
            okallP = sC.get('okall', -1)
            nq = sB.get('ubnq', -1)
            print('  %-12s %-9s %8s %8s %7s %7s %7s %8s  %-10s %-18s%s'
                  % (nm, d, okall, nq, sB.get('ube', 0), sB.get('fast', 0),
                     sB.get('slow', 0), sB.get('unwritten', 0),
                     '%d/%d/%d' % (sB.get('lpmain', 0), sB.get('lp8', 0), sB.get('lp4', 0)),
                     '%d→%d (%+.1f%%)' % (sC.get('lane', 0), sB.get('lane', 0),
                                          100.0 * (sB.get('lane', 0) - sC.get('lane', 0))
                                          / max(1, sC.get('lane', 1))),
                     '' if okall else '  (入口门拒，父包同)'))
            if d != 'OK':
                bad.append('%s bn=%d 与父包不同 %s' % (nm, bn, d))
            # 认领集合必须与父包一致：入口门逐字节相同 ⇒ 只可能"同样拒"或"同样接"
            if okall != okallP:
                bad.append('%s bn=%d 认领集合变了 新包 okall=%d / 父包 %d'
                           % (nm, bn, okall, okallP))
            if sB.get('nqdrv', -1) != m:
                bad.append('%s bn=%d 驱动 Σ(q1-q0)=%d != m=%d' % (nm, bn, sB.get('nqdrv'), m))
            # 落盘覆盖完整 ⇒ 内核侧 Σnq 必须 == m（空核/对齐空洞见 NOTES §5）
            if okall == 1 and sB.get('unwritten', 0) == 0 and nq != m:
                bad.append('%s bn=%d 内核 Σnq=%d != m=%d（却无未写槽）' % (nm, bn, nq, m))
            if sB.get('unwritten', 0) != sC.get('unwritten', 0):
                bad.append('%s bn=%d 未写槽数变了 %d→%d'
                           % (nm, bn, sC.get('unwritten'), sB.get('unwritten')))
            # 快路命中必须是新包 ≤ 父包（窗口 512→256 只会更少命中）
            if sB.get('fast', 0) > sC.get('fast', 0):
                bad.append('%s bn=%d 快路命中变多 %d>%d'
                           % (nm, bn, sB.get('fast', 0), sC.get('fast', 0)))
            agg[0] += sB.get('lpmain', 0)
            agg[1] += sB.get('lp8', 0)
            agg[2] += sB.get('lp4', 0)
            agg[3] += sB.get('slow', 0)
            agg[4] += sB.get('fast', 0)
            agg[5] += sC.get('fast', 0)
            agg[6] += sC.get('slow', 0)
            per[nm] = (k, sB, sC)
        fN, fP, sP = agg[4], agg[5], agg[6]
        print('  合计：主 16 宽循环 %d 次 / 尾 8 宽 %d 次 / 尾 4 宽 %d 次 / 逐查询慢路 %d 次'
              % (agg[0], agg[1], agg[2], agg[3]))
        print('  快路命中：父包 %d → 新包 %d（%+.1f%%）；慢路回落：父包 %d → 新包 %d（%+.1f%%）'
              % (fP, fN, (100.0 * (fN - fP) / max(1, fP)), sP, agg[3],
                 (100.0 * (agg[3] - sP) / max(1, sP))))
        # 预扫窗口 512→256 的收益完全由 kk 决定 ⇒ 把 kk 曲线单独列出来（NOTES §6 的判据就靠它）
        print('  k 曲线（快路命中率 = 在前 256/512 lane 内就填满 K 的查询占比）：')
        print('     %-5s %-5s %10s %10s %8s' % ('k', 'qa', '父包 512 窗', '新包 256 窗', '慢路增量'))
        for nm, (k, sB, sC) in per.items():
            if not nm.startswith('k') or sB.get('ubnq', 0) <= 0 or sC.get('ubnq', 0) <= 0:
                continue
            qa = 8 if (k & 1) else (4 if (k & 3) else (2 if (k & 7) else 1))
            nq = sB['ubnq']
            print('     %-5d %-5d %9.1f%% %9.1f%% %8d'
                  % (k, qa, 100.0 * sC['fast'] / nq, 100.0 * sB['fast'] / nq,
                     sB['slow'] - sC['slow']))
        if agg[0] <= 0:
            bad.append('bn=%d 主 16 宽循环一次都没跑（机制未执行）' % bn)
        if agg[1] <= 0:
            bad.append('bn=%d 尾 8 宽循环一次都没跑（机制未执行）' % bn)
        if agg[2] <= 0:
            bad.append('bn=%d 尾 4 宽循环一次都没跑（机制未执行）' % bn)

    print('\n  动态：%s（%d 项失败）' % ('PASS' if not bad else 'FAIL', len(bad)))
    for s in bad[:20]:
        print('    !!! ' + s)
    return not bad, exe_newB, exe_baseB


def why_suite():
    """复现「常设门禁 `_suite_vec.py` 编不过本血统」：裸 shim 缺 MTE2_S / Sort32 / MrgSort。"""
    print('\n== 附：`build/_suite_vec.py` 为何对本血统不可用 ==')
    p = subprocess.run([sys.executable, '-X', 'utf8', '-B',
                        os.path.join(HERE, '_suite_vec.py'), BASE],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    errs = [l for l in (p.stderr or '').split('\n') if 'error:' in l]
    print('  对**父包 %s**跑常设门禁：exit=%d，前 3 条编译错误：' % (BASE, p.returncode))
    for l in errs[:3]:
        print('    ' + l.strip()[:150])
    print('  ⇒ 父包同样编不过（不是本包引入）；裸 shim2dt.h 无 `HardEvent::MTE2_S`、无排序族桩。')


def main():
    ok1 = sec_static()
    ok2, _, _ = sec_dyn()
    if '--why-suite' in sys.argv:
        why_suite()
    print('\nRESULT: %s' % ('PASS' if (ok1 and ok2) else 'FAIL'))
    return 0 if (ok1 and ok2) else 1


if __name__ == '__main__':
    sys.exit(main())
