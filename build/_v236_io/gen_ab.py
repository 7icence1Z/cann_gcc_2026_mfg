# -*- coding: utf-8 -*-
"""[v236] 自建 A/B 对拍：真 kernel（v218 vs v236）逐字节 + numpy 独立复算。

纪律 §8.3：**不碰共享的 build/radius_io.exe 固定临时文件名**。
本脚本把两份 kernel 的 [CORE] 段各编一个**私有** exe，放在 build/_v236_io/：
    build/_v236_io/ab_v218.exe   （v218 的两态分派：D==3 ? <3> : <2>）
    build/_v236_io/ab_v236.exe   （v236 的三态分派：D==2→<2>、D==3→<3>、其余→通用路径）
用例文件、输出文件、编译产物全部落在 build/_v236_io/ 下。

三组：
  A 组（≥10 条，D∈{2,3}）：v218 与 v236 输出逐字节 0 差（打印每条差异元素数）
  B 组（≥4 条，D∈{4,5,8}）：两包各自填了多少槽、差异元素数（必须 >0）；
      并用 numpy 独立复算 D 维距离 + 环绕扫描序前 K，逐查询核对 v236 的命中集
  C 组（退化）：D=1 / bx=0 / by=0 / n=0 / m=0 / k=0 / r=0 / k>n，两包 rc 必须 0
"""
import os
import subprocess
import sys

import numpy as np

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.stderr.reconfigure(encoding='utf-8', errors='replace')

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
IO = os.path.join(ROOT, 'build', '_v236_io')
CASES = os.path.join(IO, 'cases')
LOG = os.path.join(ROOT, 'build', '_v236_ab.log')
K218 = os.path.join(ROOT, 'ops', 'radius', 'v218-wrapscan', 'op_kernel', 'radius.cpp')
K236 = os.path.join(ROOT, 'ops', 'radius', 'v236-dgeneric', 'op_kernel', 'radius.cpp')
GXX = 'g++'

OUT = []


def say(s=''):
    print(s)
    OUT.append(s)


# ------------------------------------------------------------------ C++ 驱动
DRIVER = r'''#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>
#define __aicore__
#define __gm__

__CORE__

struct AbCase {
    int64_t N = 0, M = 0, D = 0, K = 0, bx = 0, by = 0;
    bool ign = false, fp16 = false;
    float r = 0.0f;
    std::vector<int64_t> px, py;
    std::vector<uint8_t> xraw, yraw;
};

static std::string io_tok(FILE *f) {
    std::string s;
    int ch;
    while ((ch = fgetc(f)) != EOF && (ch == ' ' || ch == '\t' || ch == '\r' || ch == '\n')) {}
    while (ch != EOF && !(ch == ' ' || ch == '\t' || ch == '\r' || ch == '\n')) {
        s.push_back((char)ch);
        ch = fgetc(f);
    }
    return s;
}

static std::vector<uint8_t> io_unhex(const std::string &h) {
    std::vector<uint8_t> v(h.size() / 2, 0);
    for (size_t i = 0; i < v.size(); ++i) {
        unsigned x = 0;
        sscanf(h.c_str() + 2 * i, "%2x", &x);
        v[i] = (uint8_t)x;
    }
    return v;
}

// 与 op_kernel/Process() 同构：m<=0 / k==0 早退；bn=1（单核）；q0/q1 均分。
// 返回 canary 状态（0 = 输出缓冲区两端的哨兵未被写坏）。
static int run_dispatch(const AbCase &c, std::vector<int64_t> &out) {
    const int64_t E = c.M * c.K;
    out.assign((size_t)(2 * E), 777);
    if (c.M <= 0 || c.K <= 0) { out.clear(); return 0; }
    const int64_t PAD = 64;
    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD), 424242);
    // x/y 补零尾巴：只为让 v218 在 D==1 时按 2 维读越界不跨页（结果本来就没意义，C 组只看不崩）
    std::vector<uint8_t> xpad(c.xraw), ypad(c.yraw);
    xpad.resize(xpad.size() + 8192, 0);
    ypad.resize(ypad.size() + 8192, 0);
    __gm__ uint8_t *xp = (__gm__ uint8_t *)xpad.data();
    __gm__ uint8_t *yp = (__gm__ uint8_t *)ypad.data();
    __gm__ int64_t *px = (__gm__ int64_t *)c.px.data();
    __gm__ int64_t *py = (__gm__ int64_t *)c.py.data();
    const int64_t bn = 1;
    for (int64_t bid = 0; bid < bn; ++bid) {
        RadiusCoreArgs a;
        a.m = c.M; a.k = c.K; a.bx = c.bx; a.by = c.by; a.n = c.N;
        a.q0 = c.M * bid / bn;
        a.q1 = c.M * (bid + 1) / bn;
        if (a.q0 >= a.q1) continue;
        a.r2 = (c.r > 0.0f) ? (c.r * c.r) : 0.0f;
        a.ignSame = c.ign;
        a.seg = (c.bx > 1);
        a.x = xp; a.y = yp; a.px = px; a.py = py;
        a.o0 = big.data() + PAD;
        a.o1 = a.o0 + E;
__DISPATCH__
    }
    int canary = 0;
    for (int64_t t = 0; t < PAD; ++t) {
        if (big[(size_t)t] != 424242 || big[(size_t)(2 * E + PAD + t)] != 424242) { canary = 1; break; }
    }
    for (int64_t t = 0; t < 2 * E; ++t) out[(size_t)t] = big[(size_t)(PAD + t)];
    return canary;
}

int main(int argc, char **argv) {
    if (argc < 3) { fprintf(stderr, "usage: %s <case> <out>\n", argv[0]); return 2; }
    FILE *f = fopen(argv[1], "rb");
    if (!f) { fprintf(stderr, "no case\n"); return 2; }
    AbCase c;
    c.N = atoll(io_tok(f).c_str());
    c.M = atoll(io_tok(f).c_str());
    c.D = atoll(io_tok(f).c_str());
    c.K = atoll(io_tok(f).c_str());
    c.ign = (atoll(io_tok(f).c_str()) != 0);
    const std::string dt = io_tok(f);
    c.fp16 = (dt == "f16");
    c.r = (float)strtod(io_tok(f).c_str(), nullptr);
    c.bx = atoll(io_tok(f).c_str());
    c.by = atoll(io_tok(f).c_str());
    c.px.resize((size_t)c.bx + 1);
    for (int64_t t = 0; t <= c.bx; ++t) c.px[(size_t)t] = atoll(io_tok(f).c_str());
    c.py.resize((size_t)c.by + 1);
    for (int64_t t = 0; t <= c.by; ++t) c.py[(size_t)t] = atoll(io_tok(f).c_str());
    c.xraw = io_unhex(io_tok(f));
    c.yraw = io_unhex(io_tok(f));
    fclose(f);

    std::vector<int64_t> out;
    const int canary = run_dispatch(c, out);
    const int64_t E = c.M * c.K;
    FILE *g = fopen(argv[2], "wb");
    if (!g) { fprintf(stderr, "no out\n"); return 2; }
    fprintf(g, "%lld %d\n", (long long)E, canary);
    for (int64_t t = 0; t < E; ++t) fprintf(g, "%lld%c", (long long)out[(size_t)t], t + 1 == E ? '\n' : ' ');
    for (int64_t t = 0; t < E; ++t) fprintf(g, "%lld%c", (long long)out[(size_t)(E + t)], t + 1 == E ? '\n' : ' ');
    fclose(g);
    return 0;
}
'''

DISPATCH_V218 = '''        if (c.fp16) {
            if (c.D == 3) { RadiusRunRange<3, true>(a); } else { RadiusRunRange<2, true>(a); }
        } else {
            if (c.D == 3) { RadiusRunRange<3, false>(a); } else { RadiusRunRange<2, false>(a); }
        }'''

DISPATCH_V236 = '''        if (c.D == 2) {
            if (c.fp16) { RadiusRunRange<2, true>(a); } else { RadiusRunRange<2, false>(a); }
        } else if (c.D == 3) {
            if (c.fp16) { RadiusRunRange<3, true>(a); } else { RadiusRunRange<3, false>(a); }
        } else if (c.fp16) {
            RadiusRunRangeGeneric<true>(a, c.D);
        } else {
            RadiusRunRangeGeneric<false>(a, c.D);
        }'''


def extract_core(path):
    with open(path, 'r', encoding='utf-8') as fh:
        src = fh.read()
    b = '// ======== [CORE-BEGIN] ========'
    e = '// ======== [CORE-END] ========'
    assert b in src and e in src, path
    return src.split(b, 1)[1].split(e, 1)[0]


def build_exe(tag, kernel, dispatch):
    core = extract_core(kernel)
    src = DRIVER.replace('__CORE__', core).replace('__DISPATCH__', dispatch)
    sp = os.path.join(IO, 'ab_%s.cpp' % tag)
    exe = os.path.join(IO, 'ab_%s.exe' % tag)
    with open(sp, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(src)
    p = subprocess.run([GXX, '-O1', '-std=c++17', '-w', '-o', exe, sp],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        say('编译失败[%s]:\n%s' % (tag, (p.stderr or '')[-4000:]))
        raise SystemExit(2)
    return exe


# ------------------------------------------------------------------ 用例
def make_arrays(n, m, d, fp16, rng, scale=2.0):
    xv = rng.uniform(-scale, scale, size=(n, d)).astype(np.float32)
    yv = rng.uniform(-scale, scale, size=(m, d)).astype(np.float32)
    if fp16:
        xv = xv.astype(np.float16).astype(np.float32)
        yv = yv.astype(np.float16).astype(np.float32)
        xraw = xv.astype(np.float16).tobytes()
        yraw = yv.astype(np.float16).tobytes()
    else:
        xraw = xv.tobytes()
        yraw = yv.tobytes()
    return xv, yv, xraw, yraw


def choose_r(xv, yv, k, n):
    """让 v236 的命中密度落在 K 附近（既有截断也有空槽）。"""
    if n == 0 or xv.size == 0 or yv.size == 0:
        return 1.0
    dx = (xv[:, None, :].astype(np.float64) - yv[None, :, :].astype(np.float64))
    d2 = (dx * dx).sum(-1).reshape(-1)
    q = min(0.98, max(0.02, min(3.0 * k / n, 0.9)))
    r = float(np.sqrt(np.quantile(d2, q)))
    return max(r, 1e-3)


def bounds(v):
    p = [0]
    for v_ in v:
        p.append(p[-1] + v_)
    return p


def write_case(name, px, py, D, K, r, ign, fp16, xraw, yraw, n, m):
    bx = len(px) - 1
    by = len(py) - 1
    assert px[-1] == n and py[-1] == m, (name, px[-1], n, py[-1], m)
    path = os.path.join(CASES, name + '.txt')
    with open(path, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('%d %d %d %d %d %s\n' % (n, m, D, K, 1 if ign else 0, 'f16' if fp16 else 'f32'))
        fh.write('%s\n' % float(r).hex())
        fh.write('%d %d\n' % (bx, by))
        fh.write(' '.join(str(v) for v in px) + '\n')
        fh.write(' '.join(str(v) for v in py) + '\n')
        fh.write(xraw.hex() + '\n')
        fh.write(yraw.hex() + '\n')
    return path, n, m, bx, by


def run_exe(exe, case, out):
    p = subprocess.run([exe, case, out], capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    return p.returncode, (p.stderr or '')


def load_out(path):
    with open(path, 'r', encoding='utf-8') as fh:
        lines = fh.read().splitlines()
    if not lines:
        return -1, 0, [], []
    head = lines[0].split()
    E = int(head[0])
    canary = int(head[1]) if len(head) > 1 else 0
    r0 = [int(v) for v in lines[1].split()] if E else []
    r1 = [int(v) for v in lines[2].split()] if E else []
    return E, canary, r0, r1


# ------------------------------------------------------------------ numpy 独立复算
def decode(raw, fp16):
    if fp16:
        return np.frombuffer(raw, dtype='<f2').astype(np.float32)
    return np.frombuffer(raw, dtype='<f4').astype(np.float32)


def expected_output(px, py, D, K, r, ign, fp16, xraw, yraw):
    """按题面/底座的语义**独立**复算：[xb,xe) 接 [0,xb)，float32 逐维累加，扫描序前 K。"""
    n = px[-1]
    m = py[-1]
    bx = len(px) - 1
    by = len(py) - 1
    E = m * K
    out0 = [-1] * E
    out1 = [-1] * E
    hits_list = [0] * max(m, 0)
    if m <= 0 or K <= 0:
        return out0, out1, hits_list
    x = decode(xraw, fp16).reshape(n, D) if n else np.zeros((0, D), np.float32)
    y = decode(yraw, fp16).reshape(m, D) if m else np.zeros((0, D), np.float32)
    r32 = np.float32(r)
    r2 = np.float32(r32 * r32)
    seg = (bx > 1)
    for i in range(m):
        # 批号：最大的 b 使 py[b] <= i（与 kernel 的二分 + 单调前进等价）
        b = 0
        for t in range(by - 1, -1, -1):
            if py[t] <= i:
                b = t
                break
        yb = py[b] if seg else 0
        xb = 0
        xe = n
        if seg:
            if b < bx:
                xb = px[b]
                xe = n
            else:
                xb = 0
                xe = 0
        js = np.concatenate([np.arange(xb, xe, dtype=np.int64),
                             np.arange(0, xb, dtype=np.int64)])   # 环绕：先 [xb,xe)，再 [0,xb)
        if js.size:
            d2 = np.zeros(js.size, dtype=np.float32)
            for t in range(D):
                aa = (x[js, t] - y[i, t]).astype(np.float32)
                d2 = (d2 + (aa * aa).astype(np.float32)).astype(np.float32)
            hit = d2 <= r2
            if ign:
                hit &= ((js - xb) != (i - yb))
            hits_list[i] = int(hit.sum())
            take = js[hit][:K]
        else:
            take = np.zeros(0, np.int64)
        slot = i * K
        for t, j in enumerate(take):
            out0[slot + t] = i
            out1[slot + t] = int(j)
    return out0, out1, hits_list


def filled(r0, r1):
    return sum(1 for a, b in zip(r0, r1) if not (a == -1 and b == -1))


def diff_cnt(a0, a1, b0, b1):
    n = 0
    for t in range(len(a0)):
        if a0[t] != b0[t] or a1[t] != b1[t]:
            n += 1
    return n


# ------------------------------------------------------------------ 主流程
def main():
    os.makedirs(CASES, exist_ok=True)
    say('=' * 100)
    say('[v236] 自建 A/B 对拍（真 kernel：v218 vs v236；私有 IO 根 build/_v236_io/，不碰 build/radius_io.exe）')
    say('=' * 100)
    import hashlib
    for p in (K218, K236):
        b = open(p, 'rb').read()
        say('kernel %s\n  md5 %s  %d B  %d 行' % (p, hashlib.md5(b).hexdigest().upper(), len(b), b.count(b'\n')))
    say('')

    exe218 = build_exe('v218', K218, DISPATCH_V218)
    exe236 = build_exe('v236', K236, DISPATCH_V236)
    say('已编译私有 exe：build/_v236_io/ab_v218.exe / build/_v236_io/ab_v236.exe')
    say('')

    # ---- A 组
    A = [
        ('A01-D2-single-f32', 2, [60], [20], 4, False, False, None, 4101),
        ('A02-D2-single-f32-ign', 2, [60], [20], 4, True, False, None, 4102),
        ('A03-D3-single-f16', 3, [50], [15], 8, False, True, None, 4103),
        ('A04-D3-single-f16-ign', 3, [50], [15], 8, True, True, None, 4104),
        ('A05-D2-by2-bx1', 2, [50], [10, 15], 4, False, False, None, 4105),
        ('A06-D3-bx2-by3', 3, [10, 15], [6, 7, 8], 4, False, False, None, 4106),
        ('A07-D2-bx3-by2-f16-ign', 2, [8, 9, 10], [10, 10], 4, True, True, None, 4107),
        ('A08-D2-emptybatch', 2, [0, 10, 0, 12], [5, 0, 13, 0], 3, True, False, None, 4108),
        ('A09-D2-kgtn', 2, [12], [6], 32, False, False, None, 4109),
        ('A10-D2-mgtn', 2, [8], [40], 2, False, False, None, 4110),
        ('A11-D3-ngtm', 3, [200], [5], 4, False, False, None, 4111),
        ('A12-D2-rzero', 2, [30], [12], 4, False, False, 0.0, 4112),
        ('A13-D3-bx2-by2-dense-f16', 3, [20, 20], [7, 7], 4, False, True, None, 4113),
    ]
    say('-- A 组：D∈{2,3}（v218 与 v236 必须逐字节 0 差）' + '-' * 40)
    a_bad = 0
    for name, D, nxs, nys, K, ign, fp16, r0, seed in A:
        n = sum(nxs)
        m = sum(nys)
        rng = np.random.default_rng(seed)
        xv, yv, xraw, yraw = make_arrays(n, m, D, fp16, rng)
        r = choose_r(xv, yv, K, n) if r0 is None else r0
        px = bounds(nxs)
        py = bounds(nys)
        cp, n, m, bx, by = write_case(name, px, py, D, K, r, ign, fp16, xraw, yraw, n, m)
        o218 = os.path.join(IO, name + '.v218.out')
        o236 = os.path.join(IO, name + '.v236.out')
        rc1, _ = run_exe(exe218, cp, o218)
        rc2, _ = run_exe(exe236, cp, o236)
        E, can1, a0, a1 = load_out(o218)
        E2, can2, b0, b1 = load_out(o236)
        dn = diff_cnt(a0, a1, b0, b1)
        same_bytes = open(o218, 'rb').read() == open(o236, 'rb').read()
        exp0, exp1, _ = expected_output(px, py, D, K, r, ign, fp16, xraw, yraw)
        exp_ok = (b0 == exp0 and b1 == exp1)
        say('  %-26s D=%d bx=%d by=%d K=%2d ign=%d %s n=%3d m=%3d r=%.4f rc=%d/%d 差异元素=%d 字节全等=%s numpy复算=%s canary=%d'
            % (name, D, bx, by, K, 1 if ign else 0, 'f16' if fp16 else 'f32',
               n, m, r, rc1, rc2, dn, same_bytes, exp_ok, max(can1, can2)))
        if dn != 0 or rc1 != 0 or rc2 != 0 or not same_bytes:
            a_bad += 1
    say('  ⇒ A 组：%d 条，0 差 %d 条，异常 %d 条' % (len(A), len(A) - a_bad, a_bad))
    say('')

    # ---- B 组
    B = [
        ('B01-D4-bx2-by2-f32', 4, [12, 10], [5, 6], 3, False, False, 4201),
        ('B02-D4-bx3-by2-f32-ign', 4, [8, 9, 8], [7, 6], 4, True, False, 4202),
        ('B03-D5-bx2-by3-f16', 5, [10, 10], [4, 4, 4], 3, False, True, 4203),
        ('B04-D8-bx1-by1-f32', 8, [30], [8], 2, False, False, 4204),
        ('B05-D5-bx1-by1-f16-ign', 5, [20], [6], 4, True, True, 4205),
    ]
    say('-- B 组：D∈{4,5,8}（v218 走 2 维路径 ⇒ 必须真分岔；v236 用 numpy 逐查询复算核对）' + '-' * 20)
    b_bad = 0
    b_diff_ok = 0
    for name, D, nxs, nys, K, ign, fp16, seed in B:
        n = sum(nxs)
        m = sum(nys)
        rng = np.random.default_rng(seed)
        xv, yv, xraw, yraw = make_arrays(n, m, D, fp16, rng, scale=1.5)
        r = choose_r(xv, yv, K, n)
        px = bounds(nxs)
        py = bounds(nys)
        cp, n, m, bx, by = write_case(name, px, py, D, K, r, ign, fp16, xraw, yraw, n, m)
        o218 = os.path.join(IO, name + '.v218.out')
        o236 = os.path.join(IO, name + '.v236.out')
        rc1, _ = run_exe(exe218, cp, o218)
        rc2, _ = run_exe(exe236, cp, o236)
        E, can1, a0, a1 = load_out(o218)
        E2, can2, b0, b1 = load_out(o236)
        f218 = filled(a0, a1)
        f236 = filled(b0, b1)
        dn = diff_cnt(a0, a1, b0, b1)
        if dn > 0:
            b_diff_ok += 1
        exp0, exp1, hits_list = expected_output(px, py, D, K, r, ign, fp16, xraw, yraw)
        exp_ok = (b0 == exp0 and b1 == exp1)
        say('')
        say('  %s  D=%d bx=%d by=%d K=%d ign=%d %s n=%d m=%d r=%.6f rc=%d/%d'
            % (name, D, bx, by, K, 1 if ign else 0, 'f16' if fp16 else 'f32', n, m, r, rc1, rc2))
        ds = sum(1 for t in range(E) if (a0[t], a1[t]) != (b0[t], b1[t]))
        say('    v218(2 维路径) 填槽=%d/%d   v236(通用 D 路径) 填槽=%d/%d   差异槽=%d 差异元素=%d（>0: %s）'
            % (f218, E, f236, E, ds, dn, ds > 0))
        say('    numpy 独立复算(D=%d 距离 + 环绕扫描序前 K)：v236 逐查询全等 = %s   canary=%d'
            % (D, exp_ok, max(can1, can2)))
        say('    numpy 每查询命中数（扫描序池内，K=%d）：%s' % (K, hits_list))
        # 逐查询打印：numpy 复算的扫描序前 K vs v236 实际写出的 (row0,row1)
        bad = []
        for i in range(m):
            got = [(b0[i * K + t], b1[i * K + t]) for t in range(K) if b0[i * K + t] != -1]
            want = [(exp0[i * K + t], exp1[i * K + t]) for t in range(K) if exp0[i * K + t] != -1]
            if got != want:
                bad.append((i, want, got))
        say('    逐查询核对：一致 %d/%d 条查询；不一致 %d 条%s'
            % (m - len(bad), m, len(bad),
               ('（前 3 个反例：%s）' % bad[:3]) if bad else ''))
        if dn <= 0 or rc1 != 0 or rc2 != 0 or not exp_ok or bad:
            b_bad += 1
    say('')
    say('  ⇒ B 组：%d 条，真分岔（差异>0）%d 条，numpy 全等 %d 条，异常 %d 条'
        % (len(B), b_diff_ok, len(B) - b_bad, b_bad))
    say('')

    # ---- C 组退化
    C = [
        ('C01-D1-single-f32', 1, None, [8], [6], 4, False, False, 2.0),
        ('C02-D1-bx2-by2-f16', 1, None, [4, 4], [3, 3], 4, False, True, 2.0),
        ('C03-bx0', 2, [], [8], [4], 4, False, False, 2.0),
        ('C04-by0', 2, None, None, None, 4, False, False, 2.0),
        ('C05-n0', 2, None, [0, 0], [2, 2], 4, False, False, 2.0),
        ('C06-m0', 2, None, [8], [0, 0], 4, False, False, 2.0),
        ('C07-k0', 2, None, [8], [4], 0, False, False, 2.0),
        ('C08-r0', 2, None, [8], [4], 4, False, False, 0.0),
        ('C09-kgtn-D3', 3, None, [5], [4], 20, False, False, 3.0),
        ('C10-n0-m0', 2, None, [0], [0], 4, False, False, 2.0),
    ]
    say('-- C 组：退化输入（两包 rc 必须 0，不崩）' + '-' * 40)
    c_bad = 0
    for name, D, pxo, nxs, nys, K, ign, fp16, r in C:
        if nxs is None and nys is None:          # by0：ptr_y=[m]，m>0
            nxs = [8]
            nys = []
        n = sum(nxs)
        m = sum(nys)
        px = pxo if pxo is not None else bounds(nxs)
        py = bounds(nys)
        if name == 'C03-bx0':                     # bx=0 且 n>0：ptr_x=[n]
            px = [8]
            n = 8
        if name == 'C04-by0':                     # by=0 且 m>0：ptr_y=[m]
            py = [4]
            m = 4
        n = max(n, px[-1])
        m = max(m, py[-1])
        rng = np.random.default_rng(4300 + len(name))
        xv, yv, xraw, yraw = make_arrays(n, m, D, fp16, rng)
        cp, n, m, bx, by = write_case(name, px, py, D, K, r, ign, fp16, xraw, yraw, n, m)
        o218 = os.path.join(IO, name + '.v218.out')
        o236 = os.path.join(IO, name + '.v236.out')
        rc1, _ = run_exe(exe218, cp, o218)
        rc2, e2 = run_exe(exe236, cp, o236)
        _, can1, _, _ = load_out(o218)
        _, can2, _, _ = load_out(o236)
        _, _, b0, b1 = load_out(o236)
        exp0, exp1, _ = expected_output(px, py, D, K, r, ign, fp16, xraw, yraw)
        exp_ok = (b0 == exp0 and b1 == exp1)
        say('  %-20s D=%d bx=%d by=%d K=%d n=%d m=%d r=%s  rc(v218)=%d rc(v236)=%d canary=%d/%d numpy复算=%s %s'
            % (name, D, bx, by, K, n, m, r, rc1, rc2, can1, can2, exp_ok, e2.strip()[:60]))
        if rc1 != 0 or rc2 != 0 or not exp_ok:
            c_bad += 1
    say('  ⇒ C 组：%d 条，rc 全 0 = %s' % (len(C), c_bad == 0))
    say('')

    ok = (a_bad == 0 and b_bad == 0 and c_bad == 0)
    say('=' * 100)
    say('结论：A 组 %d/%d 条逐字节 0 差；B 组 %d/%d 条 v236 = numpy 独立复算；C 组 rc %s'
        % (len(A) - a_bad, len(A), len(B) - b_bad, len(B), '全 0' if c_bad == 0 else '有非 0'))
    say('总判定：%s' % ('PASS' if ok else 'FAIL'))
    say('=' * 100)

    with open(LOG, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('\n'.join(OUT) + '\n')
    assert b'\r' not in open(LOG, 'rb').read()
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
