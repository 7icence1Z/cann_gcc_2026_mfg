#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""补充诊断器：复用 tools/radius_hostsim.py 的驱动（只读 import，不改它），
把 check() 的"每 (用例,bn) 只报第一条不一致"换成**全元素逐位统计**，
从而回答：探针写出的 -2 到底落在哪些行、by==1 的用例是否逐位全等。

用法: python build/detail_probe.py <kernel.cpp> <out.txt>
"""
import importlib.util
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_hs():
    path = os.path.join(ROOT, 'tools', 'radius_hostsim.py')
    spec = importlib.util.spec_from_file_location('radius_hostsim_mod', path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)          # __main__ 有 guard，不会执行 main()
    return mod


MY_CHECK_FULL = r'''
// ---- [detail] 全元素逐位统计版 check ----
static long long g_mis_total = 0, g_mis_neg2 = 0, g_mis_row0 = 0, g_mis_row1 = 0;
static long long g_mis_bt1 = 0, g_mis_bt1_neg2 = 0;
static long long g_cases_by1 = 0, g_cases_bygt1 = 0;

static void check_full(const CaseIn& c, const char* tag) {
    ++g_cases;
    const int64_t by = (int64_t)c.py.size() - 1;     // 与 run_kernel 的 G_SEG=1 赋法一致
    if (by > 1) ++g_cases_bygt1; else ++g_cases_by1;
    if (c.K <= 0 || c.M <= 0) return;                 // 空输出用例不跑核心段
    const int64_t E = c.M * c.K;
    const std::vector<int64_t> want = ref_run(c);
    for (int bn : {1, 3, 7, 40}) {
        std::vector<int64_t> got;
        if (c.D == 3) {
            if (c.fp16) run_kernel<3, true>(c, got, bn);
            else        run_kernel<3, false>(c, got, bn);
        } else {
            if (c.fp16) run_kernel<2, true>(c, got, bn);
            else        run_kernel<2, false>(c, got, bn);
        }
        long long nm = 0, nn2 = 0, nr0 = 0, nr1 = 0;
        if (got.size() == want.size()) {
            for (size_t t = 0; t < want.size(); ++t) {
                if (got[t] != want[t]) {
                    ++nm;
                    if (got[t] == -2) ++nn2;
                    if ((int64_t)t < E) ++nr0; else ++nr1;
                }
            }
        }
        g_mis_total += nm;
        g_mis_neg2 += nn2;
        g_mis_row0 += nr0;
        g_mis_row1 += nr1;
        if (by > 1) { g_mis_bt1 += nm; g_mis_bt1_neg2 += nn2; }
        if (nm > 0) {
            printf("DETAIL[%s] bn=%d by=%lld mism=%lld got-2=%lld row0=%lld row1=%lld"
                   " | D=%lld K=%lld M=%lld N=%lld B=%lld r=%g ign=%d fp16=%d\n",
                   tag, bn, (long long)by, nm, nn2, nr0, nr1,
                   (long long)c.D, (long long)c.K, (long long)c.M, (long long)c.N,
                   (long long)c.B, (double)c.r, (int)c.ign, (int)c.fp16);
        }
    }
}
'''


def main():
    kernel = os.path.abspath(sys.argv[1])
    outp = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, 'build', 'detail.txt')
    hs = load_hs()
    core = hs.extract_core(kernel)

    drv = hs.DRIVER
    # 只改调用点 `check(c,` -> `check_full(c,`（定义行是 `check(const CaseIn&`，不受影响）
    drv = drv.replace('check(c,', 'check_full(c,')
    # 把全量 diff 版 check 插到 main 之前（此时 ref_run/run_kernel/put_xy 都已定义）
    assert drv.count('int main() {') == 1
    drv = drv.replace('int main() {', MY_CHECK_FULL + '\nint main() {', 1)
    # case_single/case_multi 在 check_full 定义之前 ⇒ 补一个前置声明
    assert drv.count('static void put_xy(CaseIn& c,') == 1
    drv = drv.replace('static void put_xy(CaseIn& c,',
                      'static void check_full(const CaseIn& c, const char* tag);\n'
                      'static void put_xy(CaseIn& c,', 1)
    # 在收尾行前打印总账
    tail = 'printf("\\n%d 用例, %d 处不一致\\n", g_cases, g_fail);'
    assert tail in drv
    drv = drv.replace(tail, tail + r'''
    printf("\n[detail] 用例 by==1: %lld   by>1: %lld\n", g_cases_by1, g_cases_bygt1);
    printf("[detail] 全元素不一致总数 = %lld (row0=%lld row1=%lld) 其中 got==-2 = %lld\n",
           g_mis_total, g_mis_row0, g_mis_row1, g_mis_neg2);
    printf("[detail] by>1 用例内: 不一致 = %lld, 其中 got==-2 = %lld\n", g_mis_bt1, g_mis_bt1_neg2);
    printf("[detail] by==1 用例内: 不一致 = %lld (必须为 0)\n", g_mis_total - g_mis_bt1);
''', 1)

    seg_on, pol_val = 1, 16          # RADIUS_SEG=1, RADIUS_POLICY=suffixlocal
    drv = (drv.replace('__G_SEG__', str(seg_on))
              .replace('__G_POLICY__', str(pol_val))
              .replace('__G_CAPR__', '456')
              .replace('__SEG_ASSIGN__', 'a.seg = c.ign;'))

    bdir = os.path.join(ROOT, 'build')
    os.makedirs(bdir, exist_ok=True)
    src = os.path.join(bdir, 'detail_probe.cpp')
    exe = os.path.join(bdir, 'detail_probe.exe')
    with open(src, 'w', encoding='utf-8') as f:
        f.write(hs.PRELUDE + hs.HELPER + hs.HALF_REF + core + drv)
    p = subprocess.run(['g++', '-O1', '-std=c++17', '-w', '-o', exe, src],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        print('编译失败:\n' + p.stderr[:4000])
        return 2
    r = subprocess.run([exe], capture_output=True, text=True, encoding='utf-8', errors='replace')
    lines = [l for l in r.stdout.splitlines()
             if l.startswith('[detail]') or l.startswith('DETAIL[') or '用例, ' in l]
    with open(outp, 'w', encoding='utf-8') as f:
        f.write('kernel=%s\n' % kernel)
        f.write('\n'.join(lines) + '\n')
    for l in lines[:6]:
        print(l)
    print('...')
    for l in lines[-5:]:
        print(l)
    print('已写入 %s （共 %d 行 DETAIL/汇总）' % (outp, len(lines)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
