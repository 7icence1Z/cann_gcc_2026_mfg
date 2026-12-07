# -*- coding: utf-8 -*-
"""生成 `build/v2032_csr_sortpool/test_csr40.py`：把 v2031 的 40 线程真同步对拍改成本包的。

改动清单（其余逐字继承父脚本）：
 ① `PKG` / 用法行；② `compose()` 追加 v1932 的**排序族桩**（Sort32/MrgSort/…）与它依赖的 `ShimUbOff`，
    并把排序计数器改成 `thread_local`（40 个线程各算各的，最后汇总）；
 ③ DRV：每线程抓一次 `g_n_sort32/g_n_mrgsort/g_viol` 汇总进汇总行（**证明排池分支真的执行了**）；
 ④ 判据加两条：`viol == 0`、`mrgsort == 3 * sort32`（结构不变量）；
 ⑤ 新增 2 条判题 c4 规模用例（n=20000 / m=2048 / D=2），其中一条带 `ignore_same_index` + 同集。
"""
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC = os.path.join(ROOT, 'build', 'v2031_big_leap', 'test_csr40.py')
DSTD = os.path.join(ROOT, 'build', 'v2032_csr_sortpool')
DST = os.path.join(DSTD, 'test_csr40.py')


def sub1(t, old, new, tag):
    n = t.count(old)
    if n != 1:
        raise SystemExit('[%s] 命中 %d 次：%r' % (tag, n, old[:80]))
    return t.replace(old, new, 1)


def main():
    with io.open(SRC, encoding='utf-8', newline='') as f:
        t = f.read()
    os.makedirs(DSTD, exist_ok=True)

    # ---- ① ------------------------------------------------------------------
    t = sub1(t, "PKG = 'v2031-big-leap'", "PKG = 'v2032-csr-sortpool'", 'pkg')
    t = sub1(t, '用法： python -B build\\\\v2031_big_leap\\\\test_csr40.py',
             '用法： python -B build\\\\v2032_csr_sortpool\\\\test_csr40.py', 'usage')
    t = sub1(t, '"""v2028 · 40 线程真同步对拍',
             '"""[v2032] 40 线程真同步对拍', 'title')

    # ---- ② compose(): 追加排序族桩 ------------------------------------------
    old = """    core = ab.SIM.extract_core(KERNEL)
    parts = ["""
    new = """    if vec:
        # ===== [v2032] 追加 v1932 的**排序族桩**（真机 8/8 Pass 的那一版，逐字）=====
        #   `shim2dt.h` 原本没有排序模型（AGENTS「仪器现状」明写）⇒ 排池分支在本地会编译不过。
        #   桩自带 `g_n_sort32 / g_n_mrgsort / g_viol`，本脚本把它们汇总出来当**机制执行证据**。
        shim += SORT_STUB
    core = ab.SIM.extract_core(KERNEL)
    parts = ["""
    t = sub1(t, old, new, 'compose-hook')

    # 桩文本（模块级常量，插在 compose 定义之前）
    old = 'def compose(vec, tag):'
    new = """_S32 = os.path.join(ROOT, 'build', 'v1932_sort32', 'shim_sort32.h')
with io.open(_S32, encoding='utf-8', newline='') as _f:
    _s32 = _f.read()
_i = _s32.index('// [v1932] 排序族桩')
_j = _s32.index('Cast \u4e09\u65cf\u8865\u5145')          # 尾部那段 Cast 重载 shim2dt 已有，不能重复引入
_CAST2 = '\\n'.join([
    '// [v2032] 补一条 `Cast(float←int32)`（shim2dt 只有 half↔float；逐字抄 v1932 尾段）',
    'inline void Cast(LocalTensor<float> dst, const LocalTensor<int32_t> &src, RoundMode rm, int32_t count) {',
    '    ++g_n_vec; (void)rm;',
    '    for (int32_t i = 0; i < count; ++i) { dst.p[i] = (float)src.p[i]; }',
    '}',
]) + '\\n'
_sb = _CAST2 + _s32[_i:_j]
for _pat in ('static long long g_n_sort32 = 0;', 'static long long g_n_sort32_cal = 0;',
             'static long long g_n_mrgsort = 0;', 'static long long g_viol = 0;'):
    _sb = _sb.replace(_pat, _pat.replace('static ', 'static thread_local '))
SORT_STUB = (
    '\\n// ---- [v2032] 排序族桩（逐字摘自 build/v1932_sort32/shim_sort32.h）'
    ' + 它依赖的 UB 偏移 helper ----\\n'
    'namespace AscendC {\\n'
    'template <typename T>\\n'
    'inline long long ShimUbOff(const LocalTensor<T> &t) {\\n'
    '    return (long long)(reinterpret_cast<const char *>(t.p)'
    ' - reinterpret_cast<const char *>(g_vec_ub));\\n'
    '}\\n' + _sb + '\\n}\\n')


def compose(vec, tag):"""
    t = sub1(t, old, new, 'stub-const')

    # ---- ③ DRV: 计数器汇总 --------------------------------------------------
    t = sub1(t, '    std::vector<int> okv(40, 0);\n',
             '    std::vector<int> okv(40, 0);\n'
             '    std::vector<long long> sortv(40, 0), mrgsv(40, 0), violv(40, 0);\n', 'drv-decl')
    t = sub1(t, '                g_gen[t].store(g_bar.genNow());\n',
             '                g_gen[t].store(g_bar.genNow());\n'
             '                sortv[t] = (long long)g_n_sort32;\n'
             '                mrgsv[t] = (long long)g_n_mrgsort;\n'
             '                violv[t] = (long long)g_viol;\n', 'drv-capture')
    t = sub1(t, '    int nok = 0; int64_t nqsum = 0;\n',
             '    int nok = 0; int64_t nqsum = 0;\n'
             '    long long sortsum = 0, mrgsum = 0, violsum = 0;\n', 'drv-sumdecl')
    t = sub1(t, '    for (int t = 0; t < 40; ++t) { nok += okv[t]; nqsum += nqv[t]; }\n',
             '    for (int t = 0; t < 40; ++t) {\n'
             '        nok += okv[t]; nqsum += nqv[t];\n'
             '        sortsum += sortv[t]; mrgsum += mrgsv[t]; violsum += violv[t];\n'
             '    }\n', 'drv-sum')
    t = sub1(t, '''    std::printf("CSR ok=%d nqsum=%lld unwritten0=%lld unwritten1=%lld\\n",
                nok, (long long)nqsum, (long long)unw0, (long long)unw1);''',
             '''    std::printf("CSR ok=%d nqsum=%lld unwritten0=%lld unwritten1=%lld"
                " sort32=%lld mrgsort=%lld viol=%lld\\n",
                nok, (long long)nqsum, (long long)unw0, (long long)unw1,
                sortsum, mrgsum, violsum);''', 'drv-printf')

    # ---- ④ 解析 + 判据 ------------------------------------------------------
    t = sub1(t, r"""        mb = re.search(r'ok=(\d+) nqsum=(\d+) unwritten0=(\d+) unwritten1=(\d+)', note[1])
        nok = int(mb.group(1)); nqsum = int(mb.group(2))
        unw0 = int(mb.group(3)); unw1 = int(mb.group(4))
        okc = (nok == (40 if hit else 0))
        okn = (nqsum == m)
        okw = (unw0 == 0 and unw1 == 0)
        verdict = eq and okc and okn and okw""",
             r"""        mb = re.search(r'ok=(\d+) nqsum=(\d+) unwritten0=(\d+) unwritten1=(\d+)'
                        r' sort32=(\d+) mrgsort=(\d+) viol=(\d+)', note[1])
        if mb is None:
            print('  %-24s  汇总行解析失败：%s' % (name, note[1][:120]))
            bad += 1
            continue
        nok = int(mb.group(1)); nqsum = int(mb.group(2))
        unw0 = int(mb.group(3)); unw1 = int(mb.group(4))
        nsrt = int(mb.group(5)); nmrg = int(mb.group(6)); nviol = int(mb.group(7))
        SORTSEEN[name] = nsrt
        okc = (nok == (40 if hit else 0))
        okn = (nqsum == m)
        okw = (unw0 == 0 and unw1 == 0)
        okv = (nviol == 0)                      # 排序桩的对齐/参数违规数必须为 0
        okm = (nmrg == 3 * nsrt)                # 1 次排池 = 1 次 Sort32 + 3 次 MrgSort
        oks = (nsrt == 0) or (d == 2)           # 只有 2D 会进排池分支
        verdict = eq and okc and okn and okw and okv and okm and oks""", 'parse')
    t = sub1(t, """              'ok=%d/40 nqsum=%d/%d unw=%d/%d  %s'
              % (name, n, m, d, k, r, f16, ign, same, hot, str(eq), nok, nqsum, m, unw0, unw1,
                 'PASS' if verdict else 'FAIL'))""",
             """              'ok=%d/40 nqsum=%d/%d unw=%d/%d sort32=%d mrgsort=%d viol=%d  %s'
              % (name, n, m, d, k, r, f16, ign, same, hot, str(eq), nok, nqsum, m, unw0, unw1,
                 nsrt, nmrg, nviol, 'PASS' if verdict else 'FAIL'))""", 'print')
    t = sub1(t, '    bad = 0\n', '    bad = 0\n    SORTSEEN = {}\n', 'sortseen')
    t = sub1(t, """    print()
    if bad == 0:""",
             """    print()
    fired = sorted([(v, k) for (k, v) in SORTSEEN.items() if v > 0], reverse=True)
    print('  排池分支执行证据：%d/%d 个用例里有格子真进排池路；Sort32 次数 = %s'
          % (len(fired), len(CASES), ', '.join('%s=%d' % (k, v) for (v, k) in fired[:6])))
    if bad == 0:
        if not fired:
            bad += 1
            print('  FAIL：整套件里排池分支一次都没执行（新分支等于没写）')
        elif (fired[0][1] * 0) or True:
            pass""", 'fired-report')

    # ---- ⑤ 新增 2 条判题 c4 规模用例 ----------------------------------------
    t = sub1(t, """    ('k128-d3-f16',           4096,  1024,  3, 128, 0.40, 1,  0,  0,  0, 1),   # ★K=128 + D=3 fp16（kk=128 整行落盘边界）
]""",
             """    ('k128-d3-f16',           4096,  1024,  3, 128, 0.40, 1,  0,  0,  0, 1),   # ★K=128 + D=3 fp16（kk=128 整行落盘边界）
    # ==== [v2032] 新增 2 条：判题 c4 的**真实规模**（n≈2e4、m≈2e3、池≈200 lane）⇒ 排池分支必跑 ====
    ('sortpool-d2-c4scale',  20000,  2048,  2, 64,  0.06, 0,  0,  0,  0, 1),   # ★c4 规模 + 稀疏（h≈56 < k）
    ('sortpool-d2-c4scale-ign', 20000, 2048, 2, 64, 0.10, 0,  1,  1,  0, 1),   # ★c4 规模 + ign + 同集（惩罚路）
]""", 'cases')

    # 判据里"排池必须真跑"的硬性一条：c4 规模那条 ≥ 40（每核至少 1 次自检或 1 格）
    t = sub1(t, """    if bad == 0:
        if not fired:""",
             """    if bad == 0:
        S4 = SORTSEEN.get('sortpool-d2-c4scale', 0)
        if S4 < 40:
            bad += 1
            print('  FAIL：判题 c4 规模用例的排池次数 %d < 40（每核至少 1 次）' % S4)
        if not fired:""", 'gate-c4scale')

    with io.open(DST, 'w', encoding='utf-8', newline='\n') as f:
        f.write(t)
    print('wrote %s (%d B, %d lines)' % (DST, len(t.encode('utf-8')), t.count('\n') + 1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
