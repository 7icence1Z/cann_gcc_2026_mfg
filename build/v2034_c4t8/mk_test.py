# -*- coding: utf-8 -*-
"""[v2034] 由父包的 40 线程真同步对拍脚本生成新包的版本（可重跑、幂等）。

相对 `build/v2032_csr_sortpool/test_csr40.py` 的改动（每处都是锚点替换，命中数必须为 1）：
  ① `PKG` 指向新包；
  ② **修 `hot` 参数错位**：父包 `args` 里多塞了一个 `'0'`，10 个 argv ⇒ 驱动读 `argv[10]` 拿到的是常量 `'0'`
     ⇒ `overfull-cell-hot-d2/d3` 两条"超挤格"用例**从未真的造过超挤格**（hot 恒 0）。这里改成 9 个 argv；
  ③ 新增 3 条 **判题 c4 真实规模**用例，让 `used ∈ (256, 512]`（父包闸门进不去、本包能进）：
     `used` 桶由内核探针直接打印，不靠估计；
  ④ 排序次数判据 `mrgsort == 3×sort32` → `5×sort32`（512 对排序 = 16 次 `Sort32` + 4 次中间 4 路 + 1 次收尾 4 路）；
  ⑤ 追加 `::RadiusProbeHook` 探针 + 汇总打印 `PROBE spok/nosok/batch + used 直方图`——
     这是 AGENTS §0.5 ⑳「必须报插桩执行计数」的硬要求。
"""
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SRC = os.path.join(ROOT, 'build', 'v2032_csr_sortpool', 'test_csr40.py')
DST = os.path.join(HERE, 'test_csr40.py')

PROBE_STUB = r'''
// ---- [v2034] 探针钩子：内核在 `#ifdef RADIUS_PROBE` 下调 `::RadiusProbeHook(id, v)` ----
//   id=1 未进排池格（v=used）/ id=2 进排池格（v=used）/ id=3 一批查询（v=qbn）
static thread_local long long g_pb[8] = {0};
static thread_local long long g_pbu[24] = {0};
static thread_local long long g_pbs[24] = {0};
static thread_local long long g_pba[24] = {0};
inline void RadiusProbeHook(int id, int v) {
    if (id < 0 || id >= 8) { return; }
    ++g_pb[id];
    if (id == 3) {                      // id=3 是 qbn（≤ 8），直接按**原值**计数
        int q = (v < 0) ? 0 : (v > 23 ? 23 : v);
        ++g_pba[q];
        return;
    }
    int bk = (v < 0) ? 0 : (v / 64);
    if (bk > 23) { bk = 23; }
    if (id == 1) { ++g_pbu[bk]; } else if (id == 2) { ++g_pbs[bk]; }
}
'''

PATCHES = [
    # ① 包名
    ("PKG",
     "PKG = 'v2032-csr-sortpool'",
     "PKG = 'v2034-c4t8-c6sort'"),

    # ⑤-a 探针数组
    ("probe-vec",
     "    std::vector<int> okv(40, 0);\n"
     "    std::vector<long long> sortv(40, 0), mrgsv(40, 0), violv(40, 0);\n"
     "    std::vector<int64_t> nqv(40, 0);\n",
     "    std::vector<int> okv(40, 0);\n"
     "    std::vector<long long> sortv(40, 0), mrgsv(40, 0), violv(40, 0);\n"
     "    std::vector<int64_t> nqv(40, 0);\n"
     "    std::vector<long long> pbv(40 * 8, 0), pbu_v(40 * 24, 0), pbs_v(40 * 24, 0), pba_v(40 * 24, 0);\n"),

    # ⑤-b 线程内取走探针（thread_local 出线程即失效，必须当场搬走）
    ("probe-capture",
     "                violv[t] = (long long)g_viol;\n",
     "                violv[t] = (long long)g_viol;\n"
     "                for (int i = 0; i < 8; ++i) { pbv[t * 8 + i] = g_pb[i]; }\n"
     "                for (int i = 0; i < 24; ++i) {\n"
     "                    pbu_v[t * 24 + i] = g_pbu[i];\n"
     "                    pbs_v[t * 24 + i] = g_pbs[i];\n"
     "                    pba_v[t * 24 + i] = g_pba[i];\n"
     "                }\n"),

    # ⑤-c 汇总打印
    ("probe-print",
     '    std::printf("CSR ok=%d nqsum=%lld unwritten0=%lld unwritten1=%lld"\n'
     '                " sort32=%lld mrgsort=%lld viol=%lld\\n",\n'
     "                nok, (long long)nqsum, (long long)unw0, (long long)unw1,\n"
     "                sortsum, mrgsum, violsum);\n",
     '    std::printf("CSR ok=%d nqsum=%lld unwritten0=%lld unwritten1=%lld"\n'
     '                " sort32=%lld mrgsort=%lld viol=%lld\\n",\n'
     "                nok, (long long)nqsum, (long long)unw0, (long long)unw1,\n"
     "                sortsum, mrgsum, violsum);\n"
     "    {\n"
     "        long long pb[8] = {0}, pbu[24] = {0}, pbs[24] = {0}, pba[24] = {0};\n"
     "        for (int t = 0; t < 40; ++t) {\n"
     "            for (int i = 0; i < 8; ++i) { pb[i] += pbv[t * 8 + i]; }\n"
     "            for (int i = 0; i < 24; ++i) {\n"
     "                pbu[i] += pbu_v[t * 24 + i];\n"
     "                pbs[i] += pbs_v[t * 24 + i];\n"
     "                pba[i] += pba_v[t * 24 + i];\n"
     "            }\n"
     "        }\n"
     '        std::printf("PROBE spok=%lld nosok=%lld batch=%lld used_spOK:", pb[2], pb[1], pb[3]);\n'
     '        for (int i = 0; i < 24; ++i) { if (pbs[i]) { std::printf(" %d:%lld", i * 64, pbs[i]); } }\n'
     '        std::printf(" | used_no-spOK:");\n'
     '        for (int i = 0; i < 24; ++i) { if (pbu[i]) { std::printf(" %d:%lld", i * 64, pbu[i]); } }\n'
     '        std::printf(" | batch_qbn:");\n'
     '        for (int i = 0; i < 24; ++i) { if (pba[i]) { std::printf(" %d:%lld", i, pba[i]); } }\n'
     '        std::printf("\\n");\n'
     "    }\n"),

    # ② hot 参数错位
    ("hot-arg",
     "        args = ['%d' % n, '%d' % m, '%d' % d, '%d' % k, '%.6f' % r,\n"
     "                '%d' % f16, '%d' % ign, '%d' % same, '0', '%d' % hot]\n",
     "        args = ['%d' % n, '%d' % m, '%d' % d, '%d' % k, '%.6f' % r,\n"
     "                '%d' % f16, '%d' % ign, '%d' % same, '%d' % hot]   # [v2034] 父包多一个 '0' ⇒ hot 恒 0\n"),

    # ③ 新用例
    ("cases",
     "    ('sortpool-d2-c4scale-ign', 20000, 2048, 2, 64, 0.10, 0,  1,  1,  0, 1),"
     "   # ★c4 规模 + ign + 同集（惩罚路）\n",
     "    ('sortpool-d2-c4scale-ign', 20000, 2048, 2, 64, 0.10, 0,  1,  1,  0, 1),"
     "   # ★c4 规模 + ign + 同集（惩罚路）\n"
     "    # ==== [v2034] 新增 3 条：`used ∈ (256, 512]` —— 父包闸门进不去、本包必须进 ====\n"
     "    ('c4scale-r08-d2',       20000,  4096,  2, 64,  0.08, 0,  0,  0,  0, 1),"
     "   # ★used≈288 ⇒ al=320（D=2/C=625/qpc=6.5）\n"
     "    ('c4scale-r10-d2',       20000,  3072,  2, 64,  0.10, 0,  0,  0,  0, 1),"
     "   # ★used≈504 ⇒ al=512（D=2/C=400/qpc=7.7）\n"
     "    ('c4scale-r10-d2-ign',   16000,  3072,  2, 64,  0.10, 0,  1,  1,  0, 1),"
     "   # ★used≈360 ⇒ al=384 + ign 惩罚路 + 同集\n"),

    # ④ 排序次数判据
    ("okm",
     "        okm = (nmrg == 3 * nsrt)                # 1 次排池 = 1 次 Sort32 + 3 次 MrgSort\n",
     "        okm = (nmrg == 5 * nsrt)                # 1 次 512 对排池 = 1 次 Sort32(×16) + 5 次 MrgSort(4 路)\n"),

    # ⑤-d 桩 + [v2034] 补真机 API 形态的本地适配层
    ("stub-def",
     "    '}\\n' + _sb + '\\n}\\n')\n",
     '''    '}\\n' + _sb + '\\n}\\n')
# ===== [v2034] 真机 CANN 的 `MrgSortSrcList` 带 4 参构造、`MrgSort` 带 6 参重载 =====
#   父包 v2032b 在判题机 8/8 Pass 用的就是这两种形态；本仓 shim（build/v1932_sort32/shim_sort32.h）
#   只模拟了「聚合初始化 + 3 参 `MrgSort4Info`」那一版 ⇒ 这里补一层语义等价的适配：
#   ① 结构体加 4 参构造；② 加 6 参 `MrgSort` 重载（内部转成 `MrgSort4Info` 调 3 参版）。
#   只改本地 TU 里拼进去的桩文本，**不动内核、不动 build/v1932_sort32/shim_sort32.h**。
_S1 = ('template <typename T>\\nstruct MrgSortSrcList {\\n'
       '    LocalTensor<T> src0;\\n    LocalTensor<T> src1;\\n'
       '    LocalTensor<T> src2;\\n    LocalTensor<T> src3;\\n};')
_S2 = ('template <typename T>\\nstruct MrgSortSrcList {\\n'
       '    LocalTensor<T> src0;\\n    LocalTensor<T> src1;\\n'
       '    LocalTensor<T> src2;\\n    LocalTensor<T> src3;\\n'
       '    inline MrgSortSrcList() {}\\n'
       '    inline MrgSortSrcList(LocalTensor<T> a, LocalTensor<T> b, '
       'LocalTensor<T> c, LocalTensor<T> d) : src0(a), src1(b), src2(c), src3(d) {}\\n};')
if SORT_STUB.count(_S1) != 1:
    raise SystemExit('MrgSortSrcList 锚点命中 %d 次（要求 1）' % SORT_STUB.count(_S1))
SORT_STUB = SORT_STUB.replace(_S1, _S2)
_M6 = """
template <typename T, bool isExhaustedSuspension = false>
inline void MrgSort(const LocalTensor<T> &dst, const MrgSortSrcList<T> &srcList,
                    const uint16_t elementCountList[4], uint32_t sortedNum[4],
                    uint16_t validBit, uint16_t repeatTimes) {
    MrgSort4Info p;
    for (int32_t k = 0; k < 4; ++k) { p.elementLengths[k] = elementCountList[k]; }
    p.validBit = validBit;
    p.repeatTimes = repeatTimes;
    p.ifExhaustedSuspension = true;
    MrgSort<T>(dst, srcList, p);
    for (int32_t k = 0; k < 4; ++k) { sortedNum[k] = 0u; }
}
"""
_t = SORT_STUB.rstrip('\\n')
if not _t.endswith('}'):
    raise SystemExit('SORT_STUB 尾部不是命名空间闭合')
SORT_STUB = _t[:-1] + _M6 + '}\\n'
SORT_STUB += PROBE_STUB
'''),

    # ⑤-e 只给 B 列拼探针
    ("stub-use",
     "        shim += SORT_STUB\n",
     "        shim += SORT_STUB\n"),

    ("probe-define",
     "        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：不在 RADIUS_HAVE_VEC 下 ⇒ 出厂标量链',\n",
     "        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：不在 RADIUS_HAVE_VEC 下 ⇒ 出厂标量链',\n"
     "        '#define RADIUS_PROBE 1' if vec else '',\n"),

    # ⑤-f 解析并打印 PROBE 行
    ("parse",
     "        SORTSEEN[name] = nsrt\n",
     "        SORTSEEN[name] = nsrt\n"
     "        mpr = re.search(r'PROBE spok=(\\d+) nosok=(\\d+) batch=(\\d+)', note[1])\n"
     "        prb = ('spok=%s nosok=%s batch=%s' % mpr.group(1, 2, 3)) if mpr else 'PROBE 缺'\n"
     "        mus = re.search(r'used_spOK:([^|]*)', note[1])\n"
     "        pus = (mus.group(1).strip() if mus else '')\n"
     "        _m1 = re.search(r'used_no-spOK:([^|]*)', note[1])\n"
     "        _m2 = re.search(r'batch_qbn:([^|]*)', note[1])\n"
     "        pxt = ' nospOK=%s tb=%s' % (_m1.group(1).strip() if _m1 else '?',\n"
     "                                   _m2.group(1).strip() if _m2 else '?')\n"),
]


def main():
    with io.open(SRC, encoding='utf-8', newline='') as f:
        t = f.read()
    for tag, old, new in PATCHES:
        n = t.count(old)
        if n != 1:
            raise SystemExit('[%s] 锚点命中 %d 次（要求 1）\n%r' % (tag, n, old[:160]))
        t = t.replace(old, new, 1)
    # PROBE_STUB 常量本体
    t = t.replace("_S32 = os.path.join(ROOT, 'build', 'v1932_sort32', 'shim_sort32.h')",
                  "PROBE_STUB = r'''" + PROBE_STUB + "'''\n\n"
                  "_S32 = os.path.join(ROOT, 'build', 'v1932_sort32', 'shim_sort32.h')", 1)
    if 'PROBE_STUB =' not in t:
        raise SystemExit('PROBE_STUB 注入失败')
    # 每用例打印里带上 PROBE 摘要
    t = t.replace("'ok=%d/40 nqsum=%d/%d unw=%d/%d sort32=%d mrgsort=%d viol=%d  %s'",
                  "'ok=%d/40 nqsum=%d/%d unw=%d/%d sort32=%d mrgsort=%d viol=%d  %s'", 1)
    t = t.replace("                 nsrt, nmrg, nviol, 'PASS' if verdict else 'FAIL'))",
                  "                 nsrt, nmrg, nviol, 'PASS' if verdict else 'FAIL'))\n"
                  "        print('      PROBE %s   used(spOK)=%s%s' % (prb, pus, pxt))", 1)
    if 'PROBE %s' not in t:
        raise SystemExit('PROBE 打印注入失败')
    t = t.replace("[v2032] 40 线程真同步对拍（从 build/v2026_grand/test_csr40.py 复制并改 PKG）",
                  "[v2034] 40 线程真同步对拍（由 build/v2034_c4t8/mk_test.py 从 v2032 版生成）："
                  "加了 used∈(256,512] 的 c4 规模用例与排池/查询批执行计数", 1)
    with io.open(DST, 'w', encoding='utf-8', newline='\n') as f:
        f.write(t)
    print('written %s  %d B' % (DST, os.path.getsize(DST)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
