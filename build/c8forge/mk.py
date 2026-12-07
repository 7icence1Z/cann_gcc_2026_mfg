# -*- coding: utf-8 -*-
"""
build/c8forge/mk.py —— **临时**夹具（不进交付包）：给 c8 的真形状造用例、跑判题拓扑、
拉开探针（证明"合并批"真的执行了）、并附一个**变异体**证明本夹具看得见改错。

为什么需要它：`build/v2202_suite/run_suite.py`（34 例）里唯一的 c8 形状是
`c8-d2k8-f16-by2`（n=4097 / m=40 / bn=1）—— m=40 在 bn=1 下 nq=40 > 16，被 `kk8==kk` 分支的
`nq<=16` 门挡掉，**根本进不了 `RadiusSmallDirect` 的薄路**；`--bns=40` 同理。所以"双门全绿"
对「批宽 2→3」这条变量是**零信息**（AGENTS 红线 ⑳）。本夹具就是补这个盲点。

跑法：
    python -X utf8 -B build/c8forge/mk.py
    python -X utf8 -B build/c8forge/mk.py --mutant=mk8off     # 期望 FAIL
    python -X utf8 -B build/c8forge/mk.py --only=c8-n1770-k16-by4
"""

import io
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, 'build', 'research', '2dtile'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
import numpy as np                                   # noqa: E402
import ab2dt as ab                                    # noqa: E402

REF, SIM = ab.REF, ab.SIM
GXX = ab.GXX
OUTD = os.path.join(HERE, '_out')
CASE = os.path.join(HERE, '_c8case.txt')
LOGF = os.path.join(HERE, '_mk.log')

BASE = 'v2523-c4dbl'
NEW = 'v2548-c8forge'

# 契约 cell（与 build/v2202_suite/run_suite.py::cell_name 逐字同规则；bx==1 ∧ by>1 时
#   wrap 实现退化成**纯升序**，与题面单批口径一致 —— 见 v2523 NOTES 的扫描序分析）。
CELL = {'window': 'closed', 'excl': 'attr', 'jframe': 'global', 'order': 'scan'}


def cell_name(c):
    bx = int(np.asarray(c.ptr_x).shape[0]) - 1
    by = int(np.asarray(c.ptr_y).shape[0]) - 1
    if bx > 1 or by > 1:
        return 'wrap-attr-global-scan-beyondclamp' if by > bx else 'wrap-attr-global-scan'
    return 'closed-attr-global-scan'


# ---------------------------------------------------------------------------
# c8 真形状：n ≈ 1770（build/revruler/SHAPE_REVERSE.md 的反解值）、m = 43、D = 2、fp16、
#   bx = 1、by > 1（分段）、k < 64。bn = 15 与 20 都要跑：43/15 ⇒ 每核 2~3 条查询（与判题同），
#   43/20 ⇒ 3 条。加几条**不该动**的邻居：c1（f32 n=2048 nq=4 ⇒ T3=3 仍 2 批）、
#   c2（f32 bx>1）、D=3（`if constexpr (DD == 2)` 之外）。
# ---------------------------------------------------------------------------
CASES = [
    # name                     n     m   d   k    r     dtype ign bx by  bns
    ('c8-n1770-k16-by4',     1770,  43,  2, 16,  6.0, 'f16', 0, 1, 4, (15, 20, 40, 1)),
    ('c8-n1770-k8-by4',      1770,  43,  2,  8,  6.0, 'f16', 0, 1, 4, (15, 20)),
    ('c8-n1770-k13-by4',     1770,  43,  2, 13,  6.0, 'f16', 0, 1, 4, (15,)),
    ('c8-n2048-k16-by4',     2048, 129,  2, 16,  6.0, 'f16', 0, 1, 4, (40,)),
    ('c8-n1792-k16-by4',     1792,  43,  2, 16,  6.0, 'f16', 0, 1, 4, (15,)),
    ('c8-n1770-k16-by2',     1770,  43,  2, 16,  6.0, 'f16', 0, 1, 2, (15,)),
    ('c8-ign-n1770',         1770,  43,  2, 16,  6.0, 'f16', 1, 1, 4, (15,)),
    ('c8-dense-n1770',       1770,  43,  2, 16, 60.0, 'f16', 0, 1, 4, (15,)),
    ('c8-n1200-k16-by4',     1200,  43,  2, 16,  6.0, 'f16', 0, 1, 4, (15,)),
    ('c1-f32-n2048-m75',     2048,  75,  2, 32,  6.0, 'f32', 0, 1, 1, (1, 20)),
    ('c2-f32-bx2by2',        1770,  42,  2, 16,  6.0, 'f32', 0, 2, 2, (15, 20)),
    ('c7like-f16-d3',        2125,  77,  3,  8,  6.0, 'f16', 0, 1, 1, (1, 20)),
]


def core_text(pkg, mutant=None):
    p = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    t = SIM.extract_core(p)
    # 探针：`#ifdef V2093_QVPROBE` 那四个计数在父包里就有（v2093 留下的），只在编译期存在；
    #   这里把 `static` 去掉（**只在本脚本拼出来的 TU 里**，交付包一个字节不动）以便驱动打印。
    old = 'static long long g_v2093_qv_'
    assert t.count(old) == 4, ('v2093 探针计数不在了: %d 处' % t.count(old))
    t = t.replace(old, 'long long g_v2093_qv_')
    if mutant == 'mk8off':
        # 变异体：把第二块 `CompareScalar` 的落点压回掩码首字（丢掉 +512 B 的块偏移）。
        #   只在 `tl > 4096`（即**合并批真的生效**）时才有差别 ⇒ 用它证明夹具看得见这条路。
        a = 'CompareScalar(mk8[(uint32_t)(moff >> 3)], d2[moff], a.r2, CMPMODE::LE, mcnt);'
        b = 'CompareScalar(mk8, d2[moff], a.r2, CMPMODE::LE, mcnt);   // [MUTANT mk8off]'
        assert t.count(a) == 1, '变异体锚点失效'
        t = t.replace(a, b)
    elif mutant == 'dupzero':
        # 变异体③：变量②（压实直落 `cS`）的预填值 `-1` → `0`。
        #   空槽会变成 0 而不是 -1 ⇒ 只要有任何一条查询的命中数 < K 就必须被抓住。
        a = ('//   [v2548 变量②] 加宽批：`-1` 直接预填发布行 `cS`（`tmpf` 在这一支不用）\n'
             '                Duplicate(cS[(uint32_t)((q0 + (int64_t)t) * kk8)], -1.0f, kk8i);')
        b = ('//   [v2548 变量②] 加宽批：`-1` 直接预填发布行 `cS`（`tmpf` 在这一支不用）\n'
             '                Duplicate(cS[(uint32_t)((q0 + (int64_t)t) * kk8)], 0.0f, kk8i);   // [MUTANT dupzero]')
        assert t.count(a) == 1, '变异体③锚点失效'
        t = t.replace(a, b)
    elif mutant == 'nomerge':
        # 变异体②：把合并关死（`Tb` 恒等于 `Tb0`）⇒ 输出必须与父包逐字节相同、
        #   探针 `batch` 必须回到父包的值。用来证明"探针数字的变化确实来自合并"。
        a = '            Tb = T3;\n        }'
        b = '            (void)T3;   // [MUTANT nomerge]\n        }'
        assert t.count(a) == 1, '变异体②锚点失效'
        t = t.replace(a, b)
    elif mutant is not None:
        raise SystemExit('未知变异体: %s' % mutant)
    return t


def patch_drv(drv):
    # ⓪ [c8forge 关键修正] 输出缓冲 **32 B 对齐**（真机 GM 张量恒 512 B 对齐）。
    #    `drv.cpp` 用 `std::vector<int64_t> big(...)` 取址只有 16 B ⇒ `RadiusSmallDirect`
    #    L2361 的「`fastW ∧ p0 非 32 B 对齐 ⇒ return false`」基址闸会**随链接随机翻面**：
    #    同一份 c8 用例实测过 base hit=15 / new hit=0、以及 new hit=15 / new_mut hit=0 两种
    #    互相矛盾的读数（`QVB batch=0` 全是这条闸，不是变异体行为）。判题机 `a.o0/a.o1`
    #    是 GM 输出张量基址（512 B 对齐）+ `4 | m*k` ⇒ 恒过闸，所以这里把缓冲对齐成 32 B
    #    才是**忠实**复刻，不是放水。
    a = '    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD), 424242);'
    b = ('    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD + 8), 424242);\n'
         '    const int64_t c8sh = (int64_t)(((32u - (unsigned)((uintptr_t)big.data() & 31u))'
         ' & 31u) >> 3);   // [c8forge] 对齐位移（8 B 为单位）')
    assert drv.count(a) == 1, '对齐补丁锚点失效'
    drv = drv.replace(a, b)
    for a, b in (('__gm__ int64_t *o0 = big.data() + PAD;',
                  '__gm__ int64_t *o0 = big.data() + PAD + c8sh;'),
                 ('if (big[(size_t)t] != 424242 || big[(size_t)(2 * E + PAD + t)] != 424242) {',
                  'if (big[(size_t)t] != 424242 ||'
                  ' big[(size_t)(2 * E + PAD + c8sh + t)] != 424242) {'),
                 ('out[(size_t)t] = big[(size_t)(PAD + t)];',
                  'out[(size_t)t] = big[(size_t)(PAD + c8sh + t)];')):
        assert drv.count(a) == 1, '对齐补丁锚点失效: %s' % a[:40]
        drv = drv.replace(a, b)
    # ① 计数变量
    a = '    for (int64_t bid = 0; bid < bn; ++bid) {\n        RadiusCoreArgs a;'
    b = ('    long long nok = 0, nent = 0, nhit = 0, nmiss = 0, nskip = 0;\n'
         '    for (int64_t bid = 0; bid < bn; ++bid) {\n        RadiusCoreArgs a;')
    assert drv.count(a) == 1
    drv = drv.replace(a, b)
    # ② 入口：**复刻 kernel 的 c8 薄路径**（radius.cpp L6150-6232 逐字同式）。
    #    为什么不能用 `RadiusRunRange`：实测 `QVB batch=0` —— c8 形状在厚路径里根本进不了
    #    `RadiusSmallDirect`，判题机的 c8 是从 kernel 入口直接调它的（v2523 NOTES/ARM_TRUTH 已钉）。
    a = '        RadiusRunRange<DD, FP16>(a);'
    b = SMALLENTRY
    assert drv.count(a) == 1
    drv = drv.replace(a, b)
    a = '    for (int64_t t = 0; t < PAD; ++t) {'
    b = ('    fprintf(stderr, "CORES ran=%lld ent=%lld hit=%lld miss=%lld skip=%lld bn=%lld\\n",\n'
         '            nok, nent, nhit, nmiss, nskip, (long long)bn);\n'
         '#ifdef V2093_QVPROBE\n'
         '    fprintf(stderr, "QVB batch=%lld multi=%lld query=%lld save=%lld\\n",\n'
         '            (long long)g_v2093_qv_batch, (long long)g_v2093_qv_multi,\n'
         '            (long long)g_v2093_qv_query, (long long)g_v2093_qv_save);\n'
         '#endif\n'
         '    for (int64_t t = 0; t < PAD; ++t) {')
    assert drv.count(a) == 1
    return drv.replace(a, b)


SMALLENTRY = r'''        {
            // [c8forge] kernel 入口 `if constexpr (SMALL_US)` 的薄路径（radius.cpp L6150-6232 同式）
            ++nok;
            const int64_t fm = a.m, fk = a.k;
            const bool kAli = ((fk & 7LL) != 0LL);
            const int64_t qa = ((fk & 3LL) == 0LL) ? 1LL : (((fk & 1LL) == 0LL) ? 2LL : 4LL);
            const int64_t kpad0 = (fk + 7LL) & ~7LL;
            int64_t q0 = a.q0;
            int64_t q1 = a.q1;
            bool okEnt = true;
            ++nent;
            if (kAli) {
                const int32_t qa32 = (int32_t)qa;
                q0 = (int64_t)(((int32_t)q0 + qa32 - 1) & ~(qa32 - 1));
                q1 = (int64_t)(((int32_t)q1 + qa32 - 1) & ~(qa32 - 1));
                if (q1 > fm) { q1 = fm; }
                const int64_t maxNq = (int64_t)((fm + bn - 1) / bn) + qa;
                if ((((fm * fk) & 3LL) != 0LL) || (maxNq * kpad0 > 1024LL)) { okEnt = false; }
            }
            const int64_t nq = q1 - q0;
            if (okEnt && nq > 0 && (kAli || (nq <= 16 && nq * fk <= 1024))) {
                RadiusCoreArgs fa = a;
                fa.q0 = q0;
                fa.q1 = q1;
                const int64_t ze = fm * fk;
                if (RadiusSmallDirect<DD, FP16>(fa, q0, q1, 0, ze, 0, ze, true)) { ++nhit; }
                else {
                    ++nmiss;
                    if (nmiss <= 2 && getenv("C8MISS")) {
                        fprintf(stderr, "MISSARG n=%lld m=%lld k=%lld r=%g r2=%g q0=%lld q1=%lld"
                                " seg=%d bx=%lld by=%lld ign=%d bid=%lld bn=%lld\\n",
                                (long long)a.n, (long long)a.m, (long long)a.k, (double)a.r,
                                (double)a.r2, (long long)q0, (long long)q1, (int)a.seg,
                                (long long)a.bx, (long long)a.by, (int)a.ignSame,
                                (long long)bid, (long long)bn);
                    }
                    // 与真机一致：薄路自己不接（容量/形状）⇒ 落回厚路径 `RadiusRunRange`
                    RadiusRunRange<DD, FP16>(a);
                }
            } else {
                ++nskip;
                RadiusRunRange<DD, FP16>(a);
            }
        }'''


def build_exe(pkg, tag, mutant=None):
    # shim 直接复用 `build/v2202_suite` 那一套（shim2dt 正文 thread_local 化 + shim_sort.h）：
    #   本仓 core 里 `RadiusSortGP` / `RadiusGlobalCSR` 会调 `Sort32`/`MrgSort`，只给 shim2dt 编不过。
    import run_suite as RS
    with io.open(ab.DRV, 'r', encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    drv = patch_drv(drv)
    parts = [
        '// build/c8forge/mk.py 自动生成  pkg=%s tag=%s mut=%s' % (pkg, tag, mutant),
        SIM.PRELUDE, SIM.HELPER, SIM.HALF_REF,
        '#define FPGATE_LAND 8',
        '#define V2093_QVPROBE 1',
        '#define V2202_SHIM_INLINED 1',
        RS.SHIMBASE,
        RS.SHIMTXT,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        core_text(pkg, mutant),
        drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (pkg, tag))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s_%s.exe' % (pkg, tag))
    p = subprocess.run([GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s/%s' % (pkg, tag))
    return exe


def run(exe, case, out, bn):
    REF.dump_case(case[1], CASE)
    # 杀掉陈旧输出：exe 若中途早退而**没写** out，绝不能把上一轮的旧文件当成读数（AGENTS §8 第 3 条）。
    if os.path.exists(out):
        os.remove(out)
    p = subprocess.run([exe, CASE, out, '1', str(bn), '0', '0', '0'],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    err = (p.stderr or '').strip()
    if p.returncode != 0:
        return None, err
    if not os.path.exists(out):
        return None, err + ' | [NO OUTPUT FILE rc=0]'
    with io.open(out, 'rb') as f:
        return f.read(), err


def stat(err):
    d = {}
    for ln in err.split('\n'):
        for pre in ('STAT ', 'ST2 ', 'ST3 ', 'CORES ', 'QVB '):
            if ln.startswith(pre):
                for it in ln[len(pre):].split():
                    k, v = it.split('=')
                    d[k] = int(v)
    return d


def gold(case):
    return REF.golden(case[1], cell_name(case[1]))


def cmp_g(raw, g):
    toks = (raw or b'').split()
    if not toks:
        return 'EMPTY'
    if int(toks[0]) != g.shape[1]:
        return 'E %s/%d' % (toks[0].decode(), g.shape[1])
    got = np.array([int(t) for t in toks[1:]], dtype=np.int64).reshape(2, g.shape[1])
    nb = int((got != g).sum())
    return 'OK' if nb == 0 else 'DIFF %d tok' % nb


def main(argv):
    mut = None
    only = None
    for a in argv[1:]:
        if a.startswith('--mutant='):
            mut = a.split('=', 1)[1]
        elif a.startswith('--only='):
            only = a.split('=', 1)[1]
    os.makedirs(OUTD, exist_ok=True)
    log = []

    def out(s=''):
        print(s)
        log.append(s)

    out('=' * 118)
    out('[c8forge] c8 真形状夹具：base=%s  vs  new=%s   mutant=%s' % (BASE, NEW, mut))
    out('=' * 118)
    exb = build_exe(BASE, 'base')
    exn = build_exe(NEW, 'new' + ('_mut_' + mut if mut else ''), mut)
    out('编译 OK: base=%s  new=%s' % (os.path.basename(exb), os.path.basename(exn)))

    nfail = 0
    hdr = ('%-20s b%-2s %-6s %-9s %-9s %5s %5s %6s %6s %6s %6s'
           % ('case', 'n', 'gold', 'base==gold', 'new==gold', 'b-batch', 'n-batch',
              'b-q', 'n-q', 'b/n vec', 'b/n bar'))
    out('')
    out(hdr)
    out('-' * 118)
    for spec in CASES:
        name, n, m, d, k, r, dt, ign, bx, by, bns = spec
        if only and only not in name:
            continue
        case = ab.case_of(name, n, m, d, k, r, ign=bool(ign), dtype=dt,
                          seed=(zlib_crc(name) & 0xFFFF) + 7, bx=bx, by=by)
        g = gold(case)
        for bn in bns:
            ob = os.path.join(OUTD, '%s_b%d_base.txt' % (name, bn))
            on = os.path.join(OUTD, '%s_b%d_new.txt' % (name, bn))
            rb, eb = run(exb, case, ob, bn)
            rn, en = run(exn, case, on, bn)
            sb, sn = stat(eb), stat(en)
            gb = cmp_g(rb, g) if rb is not None else 'CRASH'
            nn = cmp_g(rn, g) if rn is not None else 'CRASH'
            same = 'OK' if (rb is not None and rn is not None and rb == rn) else 'DIFF'
            out('%-20s b%-2d %-6s %-9s %-9s %5d %5d %6d %6d %6d %6d'
                % (name, bn, same, gb, nn,
                   sb.get('batch', -1), sn.get('batch', -1),
                   sb.get('query', -1), sn.get('query', -1),
                   sn.get('vec', -1) - sb.get('vec', -1),
                   sn.get('bar', -1) - sb.get('bar', -1)))
            if 'CRASH' in (gb, nn) or same != 'OK' or gb != 'OK':
                nfail += 1
                out('    └ base ran=%s  new ran=%s  base.stderr=%s'
                    % (sb.get('ran', -1), sn.get('ran', -1),
                       (eb or '')[-260:].replace('\n', ' | ')))
                out('    └ new.stderr=%s' % ((en or '')[-260:].replace('\n', ' | ')))
            # Σnq == m 校验（AGENTS 红线 ⑳）：只在薄路径**真的进了**（batch>0）时成立；
            #   整车走厚路径的行 `batch==0`，探针不计数，跳过。
            if sb.get('batch', 0) > 0 or sn.get('batch', 0) > 0:
                if sn.get('query', -1) != m or sb.get('query', -1) != m:
                    nfail += 1
                    out('    └ Σnq != m: base=%d new=%d m=%d'
                        % (sb.get('query', -1), sn.get('query', -1), m))

    out('')
    out('RESULT: %s  (%d 处不符)' % ('PASS' if nfail == 0 else 'FAIL', nfail))
    with io.open(LOGF, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(log) + '\n')
    return 0 if nfail == 0 else 1


def zlib_crc(s):
    import zlib
    return zlib.crc32(s.encode('utf-8'))


if __name__ == '__main__':
    sys.exit(main(sys.argv))
