# -*- coding: utf-8 -*-
"""hypmatrix：v327 向量门控路径 vs 标量基线，在 {H1,H2,H3,H4} 16 种语义假设组合下的逐字节对拍。

一键复算：  python -B build/research/hypmatrix/run.py all
分步：      python -B build/research/hypmatrix/run.py src,tu,build,cases,run,cmp

被验证的三个可执行体（全部是**整文件编译**，不是抽 CORE 段）：
  vec     当前 ops/radius/v327-vecgate3/op_kernel/radius.cpp 原文（含 #define RADIUS_HAVE_VEC 1）
  prefix  同文件去掉 [v327-fix2] 之前的快照（build/research/rea-bisect/snapshot/radius_v327_917ff864.cpp）
          ⇒ 唯一差别 = 标量臂里那行 `if (tt.GetValue((uint32_t)jj) <= 0.0f) continue;`
  novec   当前 v327 把 `#define RADIUS_HAVE_VEC 1` 去掉 ⇒ 纯标量基线（token 级 == v325 的标量路径）
  v325    v325-multiplex 原文（交叉锚点：证明 novec 与 v325 逐字节同）

为什么要整文件编译：`#define RADIUS_HAVE_VEC 1` 在 `[CORE-BEGIN]..[CORE-END]` **之外**，
tools/radius_hostsim.py 只抽 CORE 段 ⇒ 那个仪器永远看不见向量块（AGENTS.md §0 记录的探针死代码同源问题）。

唯一被参数化的东西 = 向量 API 的位语义（shim/ascendc_sim.h，全局 g_hyp{h1,h2,h3,h4}）：
  h1 = WholeReduceMax 标量 mask 形态（0=计数 64 点 / 1=位型只看 bit6）
  h2 = WholeReduceMax 位型数组 mask 形态（0=低 64 位全选 / 1=高 64 位）
  h3 = 结果落位（0=紧凑 2r / 1=步长 32B 的 8r）
  h4 = Gather 基址域（0=字节 / 1=元素）
"""
import hashlib
import io
import os
import pickle
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
GPP = r'C:\mingw64\bin\g++.exe'
K327 = os.path.join(ROOT, 'ops', 'radius', 'v327-vecgate3', 'op_kernel', 'radius.cpp')
K325 = os.path.join(ROOT, 'ops', 'radius', 'v325-multiplex', 'op_kernel', 'radius.cpp')
KSNAP = os.path.join(ROOT, 'build', 'research', 'rea-bisect', 'snapshot', 'radius_v327_917ff864.cpp')
T327 = os.path.join(ROOT, 'ops', 'radius', 'v327-vecgate3', 'op_kernel', 'radius_tiling.h')
TK327 = os.path.join(ROOT, 'ops', 'radius', 'v327-vecgate3', 'op_kernel', 'tiling_key_radius.h')
GEN = os.path.join(HERE, 'gen')
BIN = os.path.join(HERE, 'bin')
LOG = os.path.join(HERE, 'logs')
SHIM = os.path.join(HERE, 'shim')
DRV = os.path.join(HERE, 'driver')

SRC = ['vec', 'prefix', 'novec', 'v325']
# 两个"门强制全开"探针：把标量臂那句 `if (g00<=0 && g08<=0 && g10<=0 && g18<=0) continue;` 关掉
#   ⇒ 每个 64 点块都做精确复核。它们不验证假设，而是把 §1 的充分条件**变成可测量的量**：
#     vec == openall  ⇔  门从来没有关掉"含真命中"的块（= 门是超集）；
#     openall == novec ⇔  向量路径的其余机制（Gather / 指示向量 / 精确复核）本身无损。
GATELINE = 'if (g00 <= 0.0f && g08 <= 0.0f && g10 <= 0.0f && g18 <= 0.0f) { continue; }'
EXTRA = ['oa', 'poa']
NB = 518
COMBOS = [(h1, h2, h3, h4) for h1 in (0, 1) for h2 in (0, 1) for h3 in (0, 1) for h4 in (0, 1)]
TTLINE = 'if (tt.GetValue((uint32_t)jj) <= 0.0f) { continue; }'


def w(path, text):
    d = os.path.dirname(path)
    if d and not os.path.isdir(d):
        os.makedirs(d)
    with io.open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)
    raw = io.open(path, 'rb').read()
    assert raw.count(b'\r\n') == 0, 'CRLF in %s' % path
    bad = [c for c in text if ord(c) < 0x20 and c not in '\n\t']
    assert not bad, 'control chars %r in %s' % (bad[:5], path)


def rd(path):
    return io.open(path, 'r', encoding='utf-8', newline='').read().replace('\r\n', '\n')


def sh(cmd, env=None):
    p = subprocess.run(cmd, env=env, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    return p.returncode, (p.stdout or ''), (p.stderr or '')


def ct(c):
    return 'h%d%d%d%d' % c


# ------------------------------------------------------------------ 1. 源码
def stage_src():
    s327 = rd(K327)
    assert s327.count(TTLINE) == 0, (
        '当前 v327 仍带 tt 过滤器？请人工确认后再跑（本脚本假定 [v327-fix2] 已生效）')
    s_novec = s327.replace(
        '#define RADIUS_HAVE_VEC 1',
        '// [hypmatrix] RADIUS_HAVE_VEC 关闭：本列 = 纯标量基线（token 级 == v325 的标量路径）', 1)
    assert s_novec != s327
    assert os.path.isfile(KSNAP), 'missing pre-fix snapshot %s' % KSNAP
    s_prefix = rd(KSNAP)
    assert s_prefix.count(TTLINE) == 1, 'snapshot 里没有那行 tt 过滤器，对不上'
    w(os.path.join(GEN, 'k_vec.cpp'), s327)
    w(os.path.join(GEN, 'k_prefix.cpp'), s_prefix)
    w(os.path.join(GEN, 'k_novec.cpp'), s_novec)
    w(os.path.join(GEN, 'k_v325.cpp'), rd(K325))
    # 门强制全开的两个探针（其余字节一字不动）
    oa = 'if (false) { continue; }   // [hypmatrix OA] 门强制全开：每个 64 点块都精确复核'
    assert s327.count(GATELINE) == 1 and s_prefix.count(GATELINE) == 1
    w(os.path.join(GEN, 'k_oa.cpp'), s327.replace(GATELINE, oa, 1))
    w(os.path.join(GEN, 'k_poa.cpp'), s_prefix.replace(GATELINE, oa, 1))
    w(os.path.join(GEN, 'radius_tiling.h'), rd(T327))
    w(os.path.join(GEN, 'tiling_key_radius.h'), rd(TK327))
    rows = []
    for n, p in (('vec', K327), ('prefix', KSNAP), ('v325', K325)):
        rows.append('%s  md5=%s  %s' % (n, hashlib.md5(open(p, 'rb').read()).hexdigest(), p))
    w(os.path.join(LOG, 'src_md5.txt'), '\n'.join(rows) + '\n')
    print('[src] 4 variants written')
    for r in rows:
        print('      ' + r)


# ------------------------------------------------------------------ 2. 编译单元
def stage_tu():
    for v in SRC + EXTRA:
        w(os.path.join(GEN, 'tu_%s.cpp' % v),
          '// run.py 生成：整文件编译变体 %r\n#include "k_%s.cpp"\n#include "sim_main.inc"\n'
          % (v, v))
    sys.path.insert(0, os.path.join(ROOT, 'tools'))
    import radius_hostsim as SIM
    drv = SIM.DRIVER
    a = drv.index('static void check(const CaseIn& c, const char* tag) {')
    b = drv.index('static void put_xy(CaseIn& c, std::mt19937& rng, double scale) {')
    head, tail = drv[:a], drv[b:]
    dump = r'''
// [hypmatrix] check() 换成"把用例原样落盘"：用例生成序列与 rng 抽取次序一字不动，
//   只为拿到那 519 条用例的**原始字节**（hostsim 的 check 是"顺手对参考实现"，不可复用）
static FILE *g_dump = nullptr;
static void dump_open() {
    if (!g_dump) {
        const char *p = getenv("HYP_CASES_OUT");
        g_dump = fopen(p ? p : "cases_builtin.txt", "wb");
        if (!g_dump) { fprintf(stderr, "cannot open cases out\n"); exit(9); }
    }
}
static void check(const CaseIn& c, const char* tag) {
    dump_open();
    ++g_cases;
    uint32_t rb = 0;
    memcpy(&rb, &c.r, 4);
    fprintf(g_dump, "%s %lld %lld %lld %lld %d %d %08x %lld %lld",
            tag, (long long)c.N, (long long)c.M, (long long)c.D, (long long)c.K,
            (int)c.ign, (int)c.fp16, rb,
            (long long)c.px.size() - 1, (long long)c.py.size() - 1);
    for (size_t q = 0; q < c.px.size(); ++q) fprintf(g_dump, " %lld", (long long)c.px[q]);
    for (size_t q = 0; q < c.py.size(); ++q) fprintf(g_dump, " %lld", (long long)c.py[q]);
    fprintf(g_dump, " ");
    if (c.xbuf.empty()) fprintf(g_dump, "-");
    for (size_t t = 0; t < c.xbuf.size(); ++t) fprintf(g_dump, "%02x", (unsigned)c.xbuf[t]);
    fprintf(g_dump, " ");
    if (c.ybuf.empty()) fprintf(g_dump, "-");
    for (size_t t = 0; t < c.ybuf.size(); ++t) fprintf(g_dump, "%02x", (unsigned)c.ybuf[t]);
    fprintf(g_dump, "\n");
}

'''
    tail = tail.replace('\nint main() {', '\nint hostsim_main() {', 1)
    assert 'hostsim_main' in tail
    # hostsim 的 DRIVER 原文里带 5 个由 build/v325_ab.py 现场替换的占位符；这里给它们定值。
    # 只有 run_kernel<>() 用得到它们，而本 TU 的 check() 已经被换成"只落盘用例" ⇒
    #   唯一还会实例化 run_kernel 的地方是 main() 里那段题面样例自检，取 v325 的规范值即可。
    head = (head.replace('__G_CAPR__', '1000000000')
                .replace('__G_SEG__', '1')          # seg = (bx > 1)，op_host 的规范口径
                .replace('__G_POLICY__', '0')
                .replace('__SEG_ASSIGN__', 'a.seg = (a.bx > 1);')
                .replace('__QBLK_ASSIGN__', 'a.qblk = 0;'))
    tail = (tail.replace('__SEG_ASSIGN__', 'a.seg = (a.bx > 1);')
                .replace('__QBLK_ASSIGN__', 'a.qblk = 0;'))
    tu = (SIM.PRELUDE + '\n#include "k_novec.cpp"\n' + SIM.HELPER + SIM.HALF_REF +
          head + dump + tail + '\nint main() { return hostsim_main(); }\n')
    w(os.path.join(GEN, 'tu_mkcase.cpp'), tu)
    print('[tu] %d TUs written' % (len(SRC) + len(EXTRA) + 1))


def stage_build():
    if not os.path.isdir(BIN):
        os.makedirs(BIN)
    incs = ['-I', SHIM, '-I', GEN, '-I', DRV]
    jobs = [('mkcase', 'tu_mkcase.cpp')] + [(v, 'tu_%s.cpp' % v) for v in SRC + EXTRA]
    for name, src in jobs:
        cmd = [GPP, '-O2', '-std=c++17', '-w', '-fno-fast-math'] + incs + \
              [os.path.join(GEN, src), '-o', os.path.join(BIN, name + '.exe')]
        rc, out, err = sh(cmd)
        w(os.path.join(LOG, 'build_%s.log' % name), (out or '') + (err or ''))
        if rc != 0:
            print('[build] FAIL %s' % name)
            print((err or '')[-5000:])
            raise SystemExit(1)
        print('[build] %s OK' % name)


# ------------------------------------------------------------------ 3. 用例
def stage_cases():
    env = dict(os.environ)
    env['HYP_CASES_OUT'] = os.path.join(GEN, 'cases_builtin.txt')
    rc, out, err = sh([os.path.join(BIN, 'mkcase.exe')], env=env)
    if rc != 0:
        print(err[-3000:])
        raise SystemExit(1)
    with io.open(os.path.join(GEN, 'cases_builtin.txt'), 'r', encoding='utf-8') as f:
        n = sum(1 for _ in f)
    print('[cases] builtin=%d（hostsim 内置序列，另 1 条题面样例不走 check）' % n)
    assert n == NB, 'expect %d builtin cases, got %d' % (NB, n)
    import supp_cases
    ns = supp_cases.main(os.path.join(GEN, 'cases_supp.txt'))
    txt = rd(os.path.join(GEN, 'cases_builtin.txt')) + rd(os.path.join(GEN, 'cases_supp.txt'))
    w(os.path.join(GEN, 'cases_all.txt'), txt)
    print('[cases] total=%d' % (NB + ns))


def load_out(path):
    rows = []
    for line in io.open(path, 'r', encoding='utf-8'):
        t = line.split()
        if t:
            rows.append((t[0], [int(v) for v in t[2:]], int(t[1])))
    return rows


def parse_cases(path):
    cs = []
    for line in io.open(path, 'r', encoding='utf-8'):
        t = line.split()
        N, M, D, K, ign, fp16 = (int(t[i]) for i in range(1, 7))
        bx, by = int(t[8]), int(t[9])
        assert len(t) == 14 + bx + by, 'token count %d != %d (tag %s)' % (len(t), 14 + bx + by, t[0])
        cs.append(dict(tag=t[0], N=N, M=M, D=D, K=K, ign=ign, fp16=fp16, rbits=int(t[7], 16),
                       bx=bx, by=by, px=[int(v) for v in t[10:11 + bx]],
                       py=[int(v) for v in t[11 + bx:12 + bx + by]],
                       xhex=t[12 + bx + by], yhex=t[13 + bx + by]))
    return cs


def enters_vec(c):
    """v327 的向量门控（radius.cpp:695-700）：!FP16 && !seg && n>=256，且 Process() 没早退"""
    if c['M'] <= 0 or c['K'] <= 0 or c['N'] < 256 or c['fp16']:
        return False
    return not (c['bx'] > 1 or c['by'] > 1)


def run_one(binname, cases, outname, combo, bn=1, off=0):
    cmd = [os.path.join(BIN, binname), os.path.join(GEN, cases), os.path.join(GEN, outname),
           str(combo[0]), str(combo[1]), str(combo[2]), str(combo[3]), str(bn), str(off)]
    rc, out, err = sh(cmd)
    tag = '%s_%s_bn%d_off%d' % (binname, ct(combo), bn, off)
    w(os.path.join(LOG, 'run_%s.log' % tag), (out or '') + (err or ''))
    if rc != 0:
        print('[run] FAIL %s rc=%d\n%s' % (tag, rc, (err or '')[-3000:]))
        raise SystemExit(1)
    expect = sum(1 for ln in rd(os.path.join(GEN, cases)).split('\n') if ln.strip())
    st = (err or '').strip().splitlines()
    got = int(st[-1].split('cases=')[1].split()[0]) if st and 'cases=' in st[-1] else -1
    if got != expect:
        raise SystemExit('[run] %s 解析到的用例数 %d != 文件行数 %d（用例文件有格式错）'
                         % (tag, got, expect))
    return load_out(os.path.join(GEN, outname)), st


def stage_run():
    res, stats = {}, {}
    for b in ('novec', 'v325'):
        o, s = run_one(b + '.exe', 'cases_all.txt', 'out_%s.txt' % b, (0, 0, 0, 0))
        res[b] = o
        stats[b] = s[-1] if s else ''
        print('[run] %-6s %s' % (b, stats[b]))
    for b in ('prefix', 'vec'):
        for c in COMBOS:
            o, s = run_one(b + '.exe', 'cases_all.txt', 'out_%s_%s.txt' % (b, ct(c)), c)
            res['%s_%s' % (b, ct(c))] = o
            stats['%s_%s' % (b, ct(c))] = s[-1] if s else ''
            print('[run] %-6s %s  %s' % (b, ct(c), stats['%s_%s' % (b, ct(c))]))
    pickle.dump({'res': res, 'stats': stats},
                open(os.path.join(GEN, 'res.pkl'), 'wb'))
    return res


# ------------------------------------------------------------------ 4. 比对
SETS = [('builtin', 0, NB), ('supp', NB, None), ('enters', None, None), ('all-enters', 0, None)]


def stage_gate():
    """门强制全开探针：把 §1 的充分条件变成两个可测量等式。"""
    base = load_out(os.path.join(GEN, 'out_novec.txt'))
    vec = load_out(os.path.join(GEN, 'out_vec_h0000.txt'))
    n = len(base)
    lines = ['# 门强制全开探针（cases_all.txt 全部 %d 条）' % n, '']
    for v in EXTRA:
        for c in [(0, 0, 0, 0), (1, 1, 1, 1)]:
            o, s = run_one(v + '.exe', 'cases_all.txt', 'out_%s_%s.txt' % (v, ct(c)), c)
            d_base = sum(1 for i in range(n) if o[i][1] != base[i][1])
            d_vec = sum(1 for i in range(n) if o[i][1] != vec[i][1])
            lines.append('%s_%s : vs novec = %d 条不同 ; vs vec_h0000 = %d 条不同 | %s'
                         % (v, ct(c), d_base, d_vec, s[-1] if s else ''))
    w(os.path.join(LOG, 'gate.tsv'), '\n'.join(lines) + '\n')
    print('\n'.join(lines))


def cmp_all(res):
    cs = parse_cases(os.path.join(GEN, 'cases_all.txt'))
    base = res['novec']
    assert len(base) == len(cs), '%d vs %d' % (len(base), len(cs))
    n = len(cs)
    enter = [enters_vec(c) for c in cs]
    sets = [
        ('builtin', [i for i in range(n) if i < NB]),
        ('supp', [i for i in range(n) if i >= NB]),
        ('enters_vec', [i for i in range(n) if enter[i]]),
        ('all', list(range(n))),
    ]
    lines = []
    for b in ('vec', 'prefix'):
        lines.append('### %s（vs novec 标量基线，逐字节）' % b)
        lines.append('')
        hdr = ['set', 'cases'] + [ct(c) for c in COMBOS]
        lines.append('\t'.join(hdr))
        for name, idx in sets:
            row = [name, str(len(idx))]
            for c in COMBOS:
                k = '%s_%s' % (b, ct(c))
                row.append(str(sum(1 for i in idx if res[k][i][1] != base[i][1])))
            lines.append('\t'.join(row))
        lines.append('')
    lines.append('### 交叉锚点（不挂假设）')
    lines.append('novec vs v325（全部 %d 条）：%d 条不同'
                 % (n, sum(1 for i in range(n) if res['v325'][i][1] != base[i][1])))
    lines.append('vec(h0000) vs vec(h1111)：%d 条不同'
                 % sum(1 for i in range(n) if res['vec_h0000'][i][1] != res['vec_h1111'][i][1]))
    for b in ('vec', 'prefix'):
        ks = ['%s_%s' % (b, ct(c)) for c in COMBOS]
        nd = 0
        for i in range(n):
            s = set(tuple(res[k][i][1]) for k in ks)
            if len(s) > 1:
                nd += 1
        lines.append('%s：16 个 combo 之间输出**互不相同**的用例数 = %d / %d' % (b, nd, n))
    w(os.path.join(LOG, 'matrix.tsv'), '\n'.join(lines) + '\n')

    det = ['idx\tset\ttag\tN\tM\tD\tK\tign\tfp16\tbx\tby\tE\tenters_vec\tnovec_777\t' +
           '\t'.join('%s_%s' % (b, ct(c)) for b in ('vec', 'prefix') for c in COMBOS)]
    for i, c in enumerate(cs):
        row = [str(i), 'builtin' if i < NB else 'supp', c['tag'], str(c['N']), str(c['M']),
               str(c['D']), str(c['K']), str(c['ign']), str(c['fp16']), str(c['bx']),
               str(c['by']), str(base[i][2]), str(int(enter[i])),
               str(sum(1 for v in base[i][1] if v == 777))]
        for b in ('vec', 'prefix'):
            for cc in COMBOS:
                row.append('1' if res['%s_%s' % (b, ct(cc))][i][1] != base[i][1] else '0')
        det.append('\t'.join(row))
    w(os.path.join(LOG, 'detail.tsv'), '\n'.join(det) + '\n')
    return cs, base, enter


def repro(cs, base, res, i, key):
    got = res[key][i][1]
    want = base[i][1]
    c = cs[i]
    K = c['K']
    E = c['M'] * K
    bad = [t for t in range(len(want)) if got[t] != want[t]]
    if not bad:
        return None
    first = bad[0]
    r_, s = first // E, first % E
    q, kth = s // K, s % K
    o = []
    o.append('case idx=%d tag=%s N=%d M=%d D=%d K=%d ign=%d fp16=%d bx=%d by=%d E=%d'
             % (i, c['tag'], c['N'], c['M'], c['D'], c['K'], c['ign'], c['fp16'], c['bx'],
                c['by'], E))
    o.append('  不一致元素 = %d / %d；首个 = row%d slot %d (query %d, 第 %d 个邻居) want %d got %d'
             % (len(bad), len(want), r_, s, q, kth, want[first], got[first]))
    perq = {}
    for t in bad:
        qq = (t % E) // K
        perq[qq] = perq.get(qq, 0) + 1
    qs = sorted(perq)
    o.append('  受影响查询 %d 条（共 %d）：%s' % (len(qs), c['M'],
             ', '.join('q%d:%d' % (q2, perq[q2]) for q2 in qs[:12]) + (' ...' if len(qs) > 12 else '')))
    L = [want[E + q * K + t] for t in range(K)]
    G = [got[E + q * K + t] for t in range(K)]
    o.append('  query %d  want row1 = %s' % (q, L))
    o.append('  query %d  got  row1 = %s' % (q, G))
    o.append('  （want 里 >=0 的块号 = %s）' % ','.join(str(v // 64) for v in L if v >= 0))
    o.append('  缺失的槽 want=%s got=%s'
             % ([L[t] for t in range(K) if G[t] != L[t]], [G[t] for t in range(K) if G[t] != L[t]]))
    return '\n'.join(o)


def main():
    for d in (GEN, BIN, LOG):
        if not os.path.isdir(d):
            os.makedirs(d)
    stage_arg = sys.argv[1] if len(sys.argv) > 1 else 'all'
    steps = (['src', 'tu', 'build', 'cases', 'run', 'gate', 'cmp'] if stage_arg == 'all'
             else stage_arg.split(','))
    res = None
    if 'src' in steps:
        stage_src()
    if 'tu' in steps:
        stage_tu()
    if 'build' in steps:
        stage_build()
    if 'cases' in steps:
        stage_cases()
    if 'run' in steps:
        res = stage_run()
    if 'gate' in steps:
        stage_gate()
    if 'cmp' in steps:
        if res is None:
            res = pickle.load(open(os.path.join(GEN, 'res.pkl'), 'rb'))['res']
        cs, base, enter = cmp_all(res)
        print(rd(os.path.join(LOG, 'matrix.tsv')))
        out = []
        for b in ('vec', 'prefix'):
            for c in COMBOS:
                k = '%s_%s' % (b, ct(c))
                bad = [i for i in range(len(cs)) if res[k][i][1] != base[i][1]]
                if not bad:
                    out.append('## %s : 0 反例\n' % k)
                    continue
                out.append('## %s : %d 条反例\n' % (k, len(bad)))
                out.append('反例用例 idx = %s\n' % bad)
                for i in bad[:2]:
                    out.append(repro(cs, base, res, i, k) + '\n')
        w(os.path.join(LOG, 'counterexamples.md'), '\n'.join(out))
        print('[cmp] -> logs/matrix.tsv, logs/detail.tsv, logs/counterexamples.md')


if __name__ == '__main__':
    main()
