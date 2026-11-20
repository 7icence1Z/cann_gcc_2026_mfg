# -*- coding: utf-8 -*-
"""v202-faithful vs v202-localj：本地 519 条内置用例的**逐元素**对拍（kernel 对 kernel）。

与 build/prep192/cmp_builtin.py 的区别：
  * 不再只输出 128-bit 哈希，而是把每条用例 bn=1 的两行 int64 输出**全量打印**，
    于是可以逐元素验证「只有 row1 不同，且差值恰好等于 px[b]」；
  * 同时保留 bn∈{3,7,40} 的哈希，验证多核划分不改变结果。

口径严格按 host 的 SetTiling：
  a.seg = (a.bx > 1)   a.ignSame = c.ign   a.bx/by = len(ptr)-1
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import radius_hostsim as hs  # noqa: E402

BASE = os.path.join(ROOT, 'ops', 'radius', 'v202-faithful', 'op_kernel', 'radius.cpp')
NEW = os.path.join(ROOT, 'ops', 'radius', 'v202-localj', 'op_kernel', 'radius.cpp')

DUMP_DECL = ('static int g_cases = 0;',
             'static int g_cases = 0;\n'
             'static void dump(const CaseIn& c, const char* tag);')

PROLOG = r'''
// ===== 全量逐元素对拍用：每条用例打印两行 int64 输出 + 各 bn 的哈希 =====
static uint64_t fnv64(uint64_t h, const std::vector<int64_t>& v) {
    const unsigned char* p = (const unsigned char*)v.data();
    const size_t nb = v.size() * sizeof(int64_t);
    for (size_t t = 0; t < nb; ++t) { h ^= (uint64_t)p[t]; h *= 1099511628211ULL; }
    return h;
}
static void dump(const CaseIn& c, const char* tag) {
    ++g_cases;
    const int64_t bx = (int64_t)c.px.size() - 1;
    const int64_t by = (int64_t)c.py.size() - 1;
    std::string pxs, pys;
    for (size_t t = 0; t < c.px.size(); ++t) { pxs += std::to_string((long long)c.px[t]); pxs += (t + 1 < c.px.size() ? "," : ""); }
    for (size_t t = 0; t < c.py.size(); ++t) { pys += std::to_string((long long)c.py[t]); pys += (t + 1 < c.py.size() ? "," : ""); }
    printf("C %d %s D=%lld K=%lld r=%g ign=%d fp16=%d N=%lld M=%lld bx=%lld by=%lld E=%lld px=%s py=%s\n",
           g_cases, tag, (long long)c.D, (long long)c.K, (double)c.r, (int)c.ign, (int)c.fp16,
           (long long)c.N, (long long)c.M, bx, by, (long long)(c.M * c.K),
           pxs.empty() ? "-" : pxs.c_str(), pys.empty() ? "-" : pys.c_str());
    if (c.K <= 0 || c.M <= 0) return;      // 与 check() 同样的退化守卫
    const int64_t E = c.M * c.K;
    for (int bn : {1, 3, 7, 40}) {
        std::vector<int64_t> got;
        if (c.D == 3) {
            if (c.fp16) run_kernel<3, true>(c, got, bn);
            else        run_kernel<3, false>(c, got, bn);
        } else {
            if (c.fp16) run_kernel<2, true>(c, got, bn);
            else        run_kernel<2, false>(c, got, bn);
        }
        printf("H bn=%d h1=%016llx h2=%016llx canary=%d\n", bn,
               (unsigned long long)fnv64(1469598103934665603ULL, got),
               (unsigned long long)fnv64(14695981039346656037ULL, got), g_fail);
        if (bn == 1) {
            printf("V0");
            for (int64_t t = 0; t < E; ++t) printf(" %lld", (long long)got[(size_t)t]);
            printf("\nV1");
            for (int64_t t = 0; t < E; ++t) printf(" %lld", (long long)got[(size_t)(E + t)]);
            printf("\n");
        }
    }
}
'''

TAIL = r'''
int main() {
    setvbuf(stdout, NULL, _IONBF, 0);
    setvbuf(stderr, NULL, _IONBF, 0);
    std::mt19937 rng(20261116u);
    // ---- 0. 题面样例（不吃 rng）----
    {
        CaseIn c;
        c.D = 2; c.K = 2; c.M = 1; c.N = 3; c.B = 1; c.r = 1.5f;
        c.px = {0, 3}; c.py = {0, 1};
        float xf[6] = {0.f, 0.f, 1.f, 0.f, 5.f, 5.f};
        float yf[2] = {0.f, 0.f};
        c.xbuf.assign((uint8_t*)xf, (uint8_t*)xf + sizeof(xf));
        c.ybuf.assign((uint8_t*)yf, (uint8_t*)yf + sizeof(yf));
        dump(c, "sample");
    }
__BLOCK__
    printf("TOTAL %d\n", g_cases);
    return 0;
}
'''


def build_main_block():
    src = open(os.path.join(ROOT, 'tools', 'radius_hostsim.py'), encoding='utf-8').read()
    start = src.index('    // ---- 1. 单批随机')
    end = src.index('    printf("\\n%d 用例, %d 处不一致\\n", g_cases, g_fail);')
    block = src[start:end]
    block = block.replace('check(c, ', 'dump(c, ')
    return block


def make_src(kernel):
    driver = hs.DRIVER
    driver = (driver.replace('__G_SEG__', '1')
                    .replace('__G_POLICY__', '16')
                    .replace('__G_CAPR__', '456')
                    .replace('__SEG_ASSIGN__', 'a.seg = (a.bx > 1);'))
    assert DUMP_DECL[0] in driver
    driver = driver.replace(DUMP_DECL[0], DUMP_DECL[1], 1)
    cut = driver.index('int main(')
    body = driver[:cut].replace('check(c, tag);', 'dump(c, tag);')
    core = hs.extract_core(kernel)
    main = TAIL.replace('__BLOCK__', build_main_block())
    return hs.PRELUDE + hs.HELPER + hs.HALF_REF + core + body + PROLOG + main


def run_kernel(kernel, tag):
    srcp = os.path.join(HERE, 'elem_%s.cpp' % tag)
    exe = os.path.join(HERE, 'elem_%s.exe' % tag)
    with open(srcp, 'w', encoding='utf-8', newline='\n') as f:
        f.write(make_src(kernel))
    p = subprocess.run(['g++', '-O1', '-std=c++17', '-w', '-o', exe, srcp],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        raise SystemExit('编译失败 [%s]:\n%s\n%s' % (tag, (p.stderr or '')[:6000], (p.stdout or '')[:2000]))
    r = subprocess.run([exe], capture_output=True, text=True, encoding='utf-8', errors='replace')
    if r.returncode != 0:
        raise SystemExit('运行失败 [%s] rc=%d\n%s' % (tag, r.returncode, (r.stderr or '')[-4000:]))
    if r.stderr.strip():
        print('stderr[%s] 尾部: %s' % (tag, r.stderr.strip()[-500:]), file=sys.stderr)
    with open(os.path.join(HERE, 'elem_%s.dump.txt' % tag), 'w', encoding='utf-8', newline='\n') as f:
        f.write(r.stdout)
    return r.stdout


def parse(text):
    cases = []
    cur = None
    for ln in text.splitlines():
        if ln.startswith('C '):
            parts = ln.split()
            kv = {'tag': parts[2]}
            for p in parts[3:]:
                k, _, v = p.partition('=')
                kv[k] = v
            cur = {'meta': kv, 'h': {}, 'row0': None, 'row1': None}
            cases.append(cur)
        elif ln.startswith('H bn='):
            assert cur is not None
            parts = ln.split()
            bn = int(parts[1].split('=')[1])
            cur['h'][bn] = (int(parts[2].split('=')[1], 16), int(parts[3].split('=')[1], 16), int(parts[4].split('=')[1]))
        elif ln.startswith('V0'):
            cur['row0'] = [int(x) for x in ln.split()[1:]]
        elif ln.startswith('V1'):
            cur['row1'] = [int(x) for x in ln.split()[1:]]
    return cases


def main():
    if len(sys.argv) > 1 and sys.argv[1] == '--parse-only':
        pass
    else:
        run_kernel(BASE, 'base')
        run_kernel(NEW, 'new')
    ta = open(os.path.join(HERE, 'elem_base.dump.txt'), encoding='utf-8').read()
    tb = open(os.path.join(HERE, 'elem_new.dump.txt'), encoding='utf-8').read()
    da, db = parse(ta), parse(tb)
    assert len(da) == len(db), '用例数不一致: %d vs %d' % (len(da), len(db))

    # ---- 元数据一致 + 哈希（bn=3/7/40）一致 ----
    meta_fields = ('tag', 'D', 'K', 'r', 'ign', 'fp16', 'N', 'M', 'bx', 'by', 'E', 'px', 'py')
    bad_meta = [(i, f, da[i]['meta'].get(f), db[i]['meta'].get(f)) for i in range(len(da))
                for f in meta_fields if da[i]['meta'].get(f) != db[i]['meta'].get(f)]
    assert not bad_meta, '元数据不一致: %r' % bad_meta[:5]
    canary = sum(v[2] for c in da + db for v in c['h'].values())
    hash_bad = [i for i in range(len(da))
                if da[i]['h'] and len({da[i]['h'][bn][:2] for bn in (1, 3, 7, 40)}) != 1]
    hash_bad_new = [i for i in range(len(db))
                    if db[i]['h'] and len({db[i]['h'][bn][:2] for bn in (1, 3, 7, 40)}) != 1]
    hash_cross = [i for i in range(len(da))
                  if da[i]['h'] and da[i]['h'][1][:2] != db[i]['h'][1][:2]]

    # ---- 分组统计 ----
    n_all = len(da)
    single, multi, degen = [], [], []
    for i, c in enumerate(da):
        m = c['meta']
        if int(m['E']) == 0:
            degen.append(i)
            continue
        (single if int(m['bx']) == 1 else multi).append(i)

    def rows(c):
        return c['row0'], c['row1']

    # 1) row0 必须逐元素完全相同（所有用例，包括多批）
    row0_diff = []
    for i, c in enumerate(da):
        if c['row0'] is None:
            continue
        a0, _ = rows(c)
        b0, _ = rows(db[i])
        if a0 != b0:
            row0_diff.append(i)

    # 2) 单批：两行都必须逐元素相同
    single_diff = []
    for i in single:
        c = da[i]
        if c['row0'] != db[i]['row0'] or c['row1'] != db[i]['row1']:
            single_diff.append(i)

    # 3) 多批：只有 row1 允许差，且差值必须恰好 = px[b]
    multi_report = []
    multi_viol = []
    for i in multi:
        m = da[i]['meta']
        K = int(m['K']); M = int(m['M'])
        px = [int(x) for x in m['px'].split(',')]
        py = [int(x) for x in m['py'].split(',')]
        bx, by = int(m['bx']), int(m['by'])
        a0, a1 = da[i]['row0'], da[i]['row1']
        b0, b1 = db[i]['row0'], db[i]['row1']
        nhit = sum(1 for t in range(M * K) if a0[t] != -1)
        ndiff = 0
        good = True
        bad_examples = []
        for qi in range(M):
            # 查询 qi 的批号：py[b] <= qi < py[b+1]
            b = -1
            for bb in range(by):
                if py[bb] <= qi < py[bb + 1]:
                    b = bb
                    break
            for t in range(K):
                s = qi * K + t
                if a0[s] == -1:
                    if b0[s] != -1 or a1[s] != -1 or b1[s] != -1:
                        good = False
                        bad_examples.append(('unfilled', s, a0[s], a1[s], b0[s], b1[s]))
                    continue
                # 命中槽：row0 必须相同；row1 差值必须 = px[b]
                if b0[s] != a0[s]:
                    good = False
                    bad_examples.append(('row0', s, a0[s], a1[s], b0[s], b1[s]))
                    continue
                if a1[s] != -1:
                    want = a1[s] - px[b]
                    if b1[s] != want:
                        good = False
                        bad_examples.append(('row1', s, a1[s], b1[s], px[b], want))
                    if b1[s] != a1[s]:
                        ndiff += 1
        if not good:
            multi_viol.append((i, m['tag'], bad_examples[:8]))
        multi_report.append({
            'idx': i, 'tag': m['tag'], 'D': m['D'], 'K': K, 'r': m['r'], 'ign': m['ign'],
            'fp16': m['fp16'], 'N': m['N'], 'M': M, 'bx': bx, 'by': by, 'E': M * K,
            'px': px, 'py': py, 'nhit': nhit, 'ndiff': ndiff, 'good': good,
        })

    print('== 用例集合 ==')
    print('用例总数: %d  (E>0: %d, E==0 退化: %d)' % (n_all, n_all - len(degen), len(degen)))
    print('bx==1 单批: %d ; bx>=2 多批: %d' % (len(single), len(multi)))
    print('bx/by 直方图: %s' % sorted(set((int(c["meta"]["bx"]), int(c["meta"]["by"])) for c in da)))
    print('CANARY 越界写计数(两包合计): %d' % canary)
    print()
    print('== 逐元素对拍 ==')
    print('1) row0 逐元素不同用例数: %d / %d  (要求 0)' % (len(row0_diff), n_all - len(degen)))
    print('2) bx==1 单批两行不同用例数: %d / %d  (要求 0)' % (len(single_diff), len(single)))
    print('3) bx>=2 多批: %d 例, 其中 row1 与「base-row1 minus px[b]」不符的: %d 例 (要求 0)'
          % (len(multi), len(multi_viol)))
    print('4) 每包内部 bn∈{1,3,7,40} 哈希不一致的用例: base %d / new %d  (要求 0/0，多核划分不改变结果)'
          % (len(hash_bad), len(hash_bad_new)))
    print('   与底座输出不同的用例(bn=1): %d (应 = 多批里有 row1 差的用例数 = %d)'
          % (len(hash_cross), sum(1 for r in multi_report if r['ndiff'] > 0)))
    if multi_viol:
        for v in multi_viol:
            print('   VIOL %r' % (v,))
    print()
    print('== 17 条多批用例逐条明细 ==')
    hdr = '  #  tag      D K   r  ign f16   N    M  bx by   E  hits  row1_diffs  px                      py'
    print(hdr)
    for r in multi_report:
        print('  %-3d %-7s %d %-3d %-4s %d   %d   %-4s %-4d %d  %d  %-4d %-5d %-11d %-22s %s' % (
            r['idx'], r['tag'], int(r['D']), r['K'], r['r'], int(r['ign']), int(r['fp16']),
            r['N'], r['M'], r['bx'], r['by'], r['E'], r['nhit'], r['ndiff'],
            ','.join(map(str, r['px'])), ','.join(map(str, r['py']))))
    # 全部 row1 差值的集合（应为各用例自己的 px[b]）
    print()
    print('== 结论 ==')
    ok = (not row0_diff) and (not single_diff) and (not multi_viol) and (not hash_bad) and (not hash_bad_new)
    print('VERDICT: %s' % ('PASS 单批零差 + 多批 row1 差恰好 = px[b]' if ok else 'FAIL'))
    print('总元素数(两行合计, 两包各一份): %d' % sum(2 * int(c['meta']['E']) for c in da))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
