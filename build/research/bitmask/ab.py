# -*- coding: utf-8 -*-
"""[v328] 旧 CORE (v325-multiplex) vs 新 CORE (v328-bitmask) 逐字节对拍。

两条通道（**两版用完全相同的 DRIVER / IO_MAIN / 用例，唯一变量 = CORE 段文本**）：

  [SUITE] hostsim 自带的 519 条用例套件（`tools/radius_hostsim.py` 里 DRIVER 的 main）。
          在 check() 的 `for (int bn : {1,3,7,40})` 循环里把每个 (case, bn) 的 kernel 输出
          dump 成 int64 二进制流，跑两版，两个 dump 文件逐字节比。
          跑 4 个配置：qblk ∈ {0,8} × (probe,bhead) ∈ {(0,0),(1,1)}。

  [IO]    hostsim 的 IO_MAIN 通道（`-DRADIUS_IOMODE`，`g++ -O1`，与 pre_submit / hostsim 同口径），
          吃本脚本构造的边界用例文件：n×k×r×d×fp16×ign×批结构×三种人工命中分布
          （0 命中 / 稀疏 / 全中），外加 `bx=1∧by>1`（ymulti）与 `by<bx`（lessy）两种
          **本地 519 条里一条都没有的批结构**（AGENTS §0.0b：本地 bx==by 是 519/519）。
          每个用例跑 4 个 (bn, qblk, probe, bhead) 配置。

用法:  python -B build/research/bitmask/ab.py
产物:  build/research/bitmask/work/ 下的 exe / 用例 / dump，日志写 ab_log.txt
"""
import importlib.util
import os
import random
import struct
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))   # .../cann_gcc_2026_mfg
OUTD = os.path.join(HERE, 'work')
HOSTSIM = os.path.join(ROOT, 'tools', 'radius_hostsim.py')
OLD_KERNEL = os.path.join(ROOT, 'ops', 'radius', 'v325-multiplex', 'op_kernel', 'radius.cpp')
NEW_KERNEL = os.path.join(ROOT, 'ops', 'radius', 'v328-bitmask', 'op_kernel', 'radius.cpp')

GLOBALS = ('static long long g_qblk = 0;\n'
           'static long long g_probe = 0;\n'
           'static long long g_bhead = 0;\n')

LOG = []


def log(msg):
    print(msg)
    LOG.append(msg)


def load_sim():
    spec = importlib.util.spec_from_file_location('radius_hostsim', HOSTSIM)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def sub1(text, old, new, tag):
    """严格替换：必须命中且只命中一次（防止静默换错地方）。"""
    n = text.count(old)
    if n != 1:
        raise SystemExit('[inject:%s] 期望命中 1 次，实际 %d 次' % (tag, n))
    return text.replace(old, new)


def driver(m, seg_rule):
    """DRIVER 的公共注入（SUITE / IO 两条通道都用）。"""
    d = m.DRIVER
    d = sub1(d, '__G_SEG__', '0', 'gseg')
    d = sub1(d, '__G_POLICY__', '0', 'gpolicy')
    d = sub1(d, '__G_CAPR__', '456', 'gcapr')
    d = sub1(d, '__SEG_ASSIGN__', 'a.seg = %s;' % seg_rule, 'segassign')
    # 分块 / 探针 / 写序三个开关都从全局拿（默认 0 ⇒ 与 hostsim 默认逐字节同）
    d = sub1(d, '__QBLK_ASSIGN__',
             'a.qblk = g_qblk; a.probe = (g_probe != 0); a.bhead = (g_bhead != 0);',
             'qblkassign')
    return d


def suite_src(m, core):
    d = driver(m, '(a.bx > 1) || (a.by > 1)')
    # 1) dump 累积器 + 在 check 的 bn 循环里落盘
    d = sub1(d, 'static void check(const CaseIn& c, const char* tag) {',
             'static std::vector<int64_t> g_ab;\n'
             'static void ab_dump(int64_t bn, const std::vector<int64_t>& v) {\n'
             '    g_ab.push_back(bn);\n'
             '    g_ab.push_back((int64_t)v.size());\n'
             '    for (size_t t = 0; t < v.size(); ++t) g_ab.push_back(v[t]);\n'
             '}\n'
             'static void check(const CaseIn& c, const char* tag) {', 'abdef')
    d = sub1(d, '        if (got.size() != want.size()) {',
             '        ab_dump(bn, got);\n        if (got.size() != want.size()) {', 'abdump')
    # 2) main 收 argv（dump 文件名 + qblk/probe/bhead），结尾把 g_ab 写出去
    d = sub1(d, 'int main() {',
             'int main(int argc, char **argv) {\n'
             '    FILE *fout = (argc > 1) ? fopen(argv[1], "wb") : nullptr;\n'
             '    if (argc > 2) g_qblk = atoll(argv[2]);\n'
             '    if (argc > 3) g_probe = atoll(argv[3]);\n'
             '    if (argc > 4) g_bhead = atoll(argv[4]);', 'mainargs')
    d = sub1(d, '    printf("\\n%d 用例, %d 处不一致\\n", g_cases, g_fail);',
             '    printf("\\n%d 用例, %d 处不一致\\n", g_cases, g_fail);\n'
             '    if (fout) { fwrite(g_ab.data(), sizeof(int64_t), g_ab.size(), fout); fclose(fout); }',
             'maindump')
    return m.PRELUDE + m.HELPER + m.HALF_REF + GLOBALS + core + d


def io_src(m, core):
    d = driver(m, '0')          # IO 通道由 DRIVER 里的 RADIUS_IOMODE 块统一置 seg
    # DRIVER 的 IOMODE 块里写死了 a.seg = (a.bx > 1)（= v314 口径）；v325 的 host 门是
    #   seg = (bx > 1) || (by > 1)   ⇒ 这里对齐到 v325，否则 bx=1∧by>1 的用例
    #   会退化成全量扫（AGENTS §8.5 说的正是这个"变体退化"陷阱）。
    d = sub1(d, '        a.ignSame = c.ign;\n        a.seg = (a.bx > 1);',
             '        a.ignSame = c.ign;\n'
             '        a.seg = (a.bx > 1) || (a.by > 1);\n'
             '        a.qblk = g_qblk;\n'
             '        a.probe = (g_probe != 0);\n'
             '        a.bhead = (g_bhead != 0);', 'ioseg')
    cut = d.index('int main(')
    iom = m.IO_MAIN
    iom = sub1(iom, '    int64_t bn = (argc > 3) ? atoll(argv[3]) : 1;',
               '    int64_t bn = (argc > 3) ? atoll(argv[3]) : 1;\n'
               '    if (argc > 4) g_qblk = atoll(argv[4]);\n'
               '    if (argc > 5) g_probe = atoll(argv[5]);\n'
               '    if (argc > 6) g_bhead = atoll(argv[6]);', 'iomain')
    return m.PRELUDE + m.HELPER + m.HALF_REF + GLOBALS + core + d[:cut] + iom


def compile_src(src, exe, extra=()):
    sp = exe + '.cpp'
    with open(sp, 'w', encoding='utf-8', newline='\n') as f:
        f.write(src)
    cmd = ['g++', '-O1', '-std=c++17', '-w'] + list(extra) + ['-o', exe, sp]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        raise SystemExit('编译失败 %s:\n%s' % (exe, (p.stderr or '')[:5000]))
    return exe


# ---------------------------------------------------------------- 用例构造
def pack_pts(pts, fp16):
    fmt = '<e' if fp16 else '<f'
    out = bytearray()
    for p in pts:
        for c in p:
            out += struct.pack(fmt, float(c))
    return bytes(out)


def make_pts(rng, cnt, d, data, src=None):
    if data == 'far':
        return [[rng.uniform(100.0, 101.0) for _ in range(d)] for _ in range(cnt)]
    if data == 'coincide':
        if src is None:
            raise SystemExit('coincide 需要源点集')
        return [list(src[i % len(src)]) for i in range(cnt)]
    return [[rng.uniform(-2.0, 2.0) for _ in range(d)] for _ in range(cnt)]


def cuts_for(rng, total, nb, empties=0):
    """nb 段的 ptr（长度 nb+1，首 0 尾 total，单调不减，允许空批）。"""
    mid = sorted(rng.randint(0, total) for _ in range(nb - 1))
    cuts = [0] + mid + [total]
    for k in range(min(empties, len(cuts))):
        cuts[k] = 0 if k == 0 else cuts[k - 1]      # 造空批（相邻相等）
    return cuts


def make_case(rng, n, m_, d, k, ign, fp16, r, batch, data):
    x = make_pts(rng, n, d, 'spread')
    y = make_pts(rng, m_, d, data, src=x)
    if batch == 'single':
        px, py = [0, n], [0, m_]
    elif batch == 'multi':
        px = cuts_for(rng, n, 3, empties=1)
        py = cuts_for(rng, m_, 3)
    elif batch == 'ymulti':                       # bx = 1 ∧ by > 1（用例 8 的形状类）
        px, py = [0, n], cuts_for(rng, m_, 3, empties=1)
    elif batch == 'lessy':                        # by = 1 < bx
        px, py = cuts_for(rng, n, 2), [0, m_]
    else:
        raise SystemExit('未知 batch=%s' % batch)
    return {'n': n, 'm': m_, 'd': d, 'k': k, 'ign': ign, 'fp16': fp16, 'r': r,
            'px': px, 'py': py, 'x': x, 'y': y}


def write_case(path, c):
    toks = [str(c['n']), str(c['m']), str(c['d']), str(c['k']), str(c['ign']),
            'f16' if c['fp16'] else 'f32', repr(c['r']),
            str(len(c['px']) - 1), str(len(c['py']) - 1)]
    toks += [str(v) for v in c['px']]
    toks += [str(v) for v in c['py']]
    toks.append(pack_pts(c['x'], c['fp16']).hex())
    toks.append(pack_pts(c['y'], c['fp16']).hex())
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(' '.join(toks) + '\n')


N_VALS = [1, 7, 8, 9, 15, 16, 17, 63, 64, 65, 200]
K_VALS = [1, 2, 4, 32, 64, 128]
R_VALS = [0.0, 1e-30, 0.3, 1.0, 1e30]
BATCH = ['single', 'multi', 'ymulti', 'lessy']
DATA = ['spread', 'far', 'coincide']

BASE = [
    dict(n=17, m_=9, d=2, k=4, ign=1, fp16=0, r=1.0, batch='single', data='spread'),
    dict(n=65, m_=33, d=3, k=64, ign=0, fp16=1, r=0.3, batch='multi', data='spread'),
    dict(n=64, m_=200, d=2, k=32, ign=1, fp16=1, r=1e30, batch='ymulti', data='coincide'),
    dict(n=8, m_=1, d=3, k=128, ign=0, fp16=0, r=1e-30, batch='lessy', data='far'),
]


def case_specs():
    """一维扫描 + 随机抽样 + 少量手写退化格（去重后返回）。"""
    specs = []

    def add(**kw):
        specs.append(kw)

    for b in BASE:
        for n in N_VALS:
            t = dict(b); t['n'] = n; add(**t)
        for k in K_VALS:
            t = dict(b); t['k'] = k; add(**t)
        for r in R_VALS:
            t = dict(b); t['r'] = r; add(**t)
        for d in (2, 3):
            t = dict(b); t['d'] = d; add(**t)
        for f in (0, 1):
            t = dict(b); t['fp16'] = f; add(**t)
        for ig in (0, 1):
            t = dict(b); t['ign'] = ig; add(**t)
        for bt in BATCH:
            t = dict(b); t['batch'] = bt; add(**t)
        for dt in DATA:
            t = dict(b); t['data'] = dt; add(**t)
    rng = random.Random(3280328)
    for _ in range(170):
        add(n=rng.choice(N_VALS), m_=rng.choice([1, 7, 8, 9, 17, 33, 64, 200]),
            d=rng.choice([2, 3]), k=rng.choice(K_VALS), ign=rng.choice([0, 1]),
            fp16=rng.choice([0, 1]), r=rng.choice(R_VALS),
            batch=rng.choice(BATCH), data=rng.choice(DATA))
    # 退化格（N=0 / M=0 只在 SUITE 通道覆盖：IO 通道的 X_HEX 为空 token 会破掉格式）
    for n, m_ in ((1, 1), (200, 200), (7, 1), (1, 200)):
        add(n=n, m_=m_, d=2, k=4, ign=0, fp16=0, r=1.0, batch='single', data='spread')
        add(n=n, m_=m_, d=3, k=64, ign=1, fp16=1, r=1.0, batch='multi', data='spread')
    # 去重
    seen, out = set(), []
    for s in specs:
        key = tuple(sorted(s.items()))
        if key in seen:
            continue
        seen.add(key)
        out.append(s)
    return out


# ---------------------------------------------------------------- 主流程
def run(exe, args):
    p = subprocess.run([exe] + [str(a) for a in args], capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    return p


def count_records(path):
    """dump 格式: 每记录 = bn, size, size 个 int64。"""
    import array
    with open(path, 'rb') as f:
        buf = f.read()
    a = array.array('q')
    a.frombytes(buf[:len(buf) - (len(buf) % 8)])
    i, nrec = 0, 0
    while i < len(a):
        i += 2 + a[i + 1]
        nrec += 1
    assert i == len(a), 'dump 解析错位'
    return nrec


def main():
    os.makedirs(OUTD, exist_ok=True)
    m = load_sim()
    log('== [v328] A/B: 旧 CORE（v325）vs 新 CORE（v328）==')
    core_old = m.extract_core(OLD_KERNEL)
    core_new = m.extract_core(NEW_KERNEL)
    log('CORE 段字节数: 旧 %d / 新 %d（差 %+d = %+.1f%%）'
        % (len(core_old), len(core_new), len(core_new) - len(core_old),
           100.0 * (len(core_new) - len(core_old)) / len(core_old)))

    exe = {}
    for tag, core in (('old', core_old), ('new', core_new)):
        exe[tag + '_suite'] = compile_src(suite_src(m, core), os.path.join(OUTD, tag + '_suite.exe'))
        exe[tag + '_io'] = compile_src(io_src(m, core), os.path.join(OUTD, tag + '_io.exe'),
                                       extra=('-DRADIUS_IOMODE',))
    log('4 个 exe 编好（-O1 -std=c++17；IO 通道带 -DRADIUS_IOMODE，与 hostsim 同口径）')

    total, fails = 0, 0
    # ---- 通道 1：hostsim 的 519 条套件，4 个开关配置
    for qblk in (0, 8):
        for probe, bhead in ((0, 0), (1, 1)):
            tag = 'q%d-p%d-b%d' % (qblk, probe, bhead)
            dump = {}
            for side in ('old', 'new'):
                dp = os.path.join(OUTD, 'suite_%s_%s.bin' % (tag, side))
                r = run(exe[side + '_suite'], [dp, qblk, probe, bhead])
                # rc=1 在 probe/qblk 配置下是**预期**的（kernel 与 hostsim 的字面参考必然分歧，
                #   与 v325 相同的 64/519 一类）；这里只要求进程跑完、dump 文件存在。
                if r.returncode not in (0, 1) or not os.path.isfile(dp):
                    log('  !! suite %s %s 运行失败 rc=%d %s' % (tag, side, r.returncode,
                                                             (r.stderr or '')[-500:]))
                    fails += 1
                dump[side] = dp
            with open(dump['old'], 'rb') as f:
                a = f.read()
            with open(dump['new'], 'rb') as f:
                b = f.read()
            nrec = count_records(dump['old'])
            total += nrec
            ok = (a == b)
            if not ok:
                fails += 1
                nd = sum(1 for x, y in zip(a, b) if x != y)
                log('  DIFF suite %s: 字节差 %d（old %d B / new %d B）' % (tag, nd, len(a), len(b)))
            log('  [SUITE %s] %d 条 (case,bn) 记录，字节相同 = %s'
                % (tag, nrec, 'YES' if ok else 'NO'))

    # ---- 通道 2：构造边界用例
    specs = case_specs()
    cfgs = [(1, 0, 0, 0), (7, 0, 0, 0), (3, 8, 0, 0), (1, 0, 1, 1)]
    rng = random.Random(20261120)
    io_total, io_fails = 0, 0
    stat = {'slots': 0, 'filled': 0, 'zero_hit': 0, 'full_hit': 0}
    for idx, sp in enumerate(specs):
        try:
            c = make_case(rng, sp['n'], sp['m_'], sp['d'], sp['k'], sp['ign'], sp['fp16'],
                          sp['r'], sp['batch'], sp['data'])
        except SystemExit:
            raise
        cp = os.path.join(OUTD, 'c%04d.txt' % idx)
        write_case(cp, c)
        for (bn, qblk, probe, bhead) in cfgs:
            outs = {}
            for side in ('old', 'new'):
                op = os.path.join(OUTD, 'c%04d_%s.bin' % (idx, side))
                r = run(exe[side + '_io'], [cp, op, bn, qblk, probe, bhead])
                if r.returncode != 0 or not os.path.isfile(op):
                    log('  !! io c%04d %s rc=%d %s' % (idx, side, r.returncode, (r.stderr or '')[-400:]))
                    io_fails += 1
                    outs[side] = None
                    continue
                outs[side] = op
            if outs['old'] is None or outs['new'] is None:
                io_total += 1
                io_fails += 1
                continue
            with open(outs['old'], 'rb') as f:
                a = f.read()
            with open(outs['new'], 'rb') as f:
                b = f.read()
            io_total += 1
            if a != b:
                io_fails += 1
                log('  DIFF io c%04d %s bn=%d qblk=%d probe=%d bhead=%d'
                    % (idx, sp, bn, qblk, probe, bhead))
            # 覆盖统计（只统计第一个配置，避免重复计数）：确认这些用例真的命中/满槽
            if bn == 1 and qblk == 0 and probe == 0:
                txt = a.decode('ascii', 'replace').split('\n')
                e = int(txt[0])
                row1 = [int(t) for t in txt[2].split()] if len(txt) > 2 else []
                nf = sum(1 for t in row1 if t != -1)
                stat['slots'] += e
                stat['filled'] += nf
                if e > 0:
                    if nf == 0:
                        stat['zero_hit'] += 1
                    elif nf == e:
                        stat['full_hit'] += 1
    log('  [IO] 命中分布: 总槽 %d / 已填 %d（%.1f%%）；零命中用例 %d 条、全中用例 %d 条'
        % (stat['slots'], stat['filled'],
           100.0 * stat['filled'] / max(1, stat['slots']), stat['zero_hit'], stat['full_hit']))
    log('  [IO] %d 条用例 × %d 个配置 = %d 组比对，失败 %d'
        % (len(specs), len(cfgs), io_total, io_fails))

    total += io_total
    fails += io_fails
    log('')
    log('== 汇总: %d 组比对（SUITE %d + IO %d），失败 %d =='
        % (total, total - io_total, io_total, fails))
    with open(os.path.join(HERE, 'ab_log.txt'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(LOG) + '\n')
    return 0 if fails == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
