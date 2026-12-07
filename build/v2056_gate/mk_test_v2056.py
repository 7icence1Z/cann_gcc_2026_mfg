# -*- coding: utf-8 -*-
"""[v2056] 由 build/v2051_csr/test_v2051.py 机械生成 40 线程真同步门禁。

只改五处（其余逐字保留，含 5 s 死锁诊断 / 逐线程假 UB / A 列 golden 链）：
  ① PKG / OUTD 指向 v2056-csr-halo2d 与 build/v2056_gate/_out；
  ② 头部注释整段重写（本包只关心 2D 光环 + `cB/cE` 静态 C 修复）；
  ③ DRV 的 PROBE 汇总多打一个 `halo=`（探针 id=5 = 光环格数）；
  ④ CASES 换成 c4 真实形状（含 ignSame / 稀疏 / 中密 / 超密 / 稀疏到底 / hot 聚簇）
     + c5 D=3 回归 + 让 `haloG` 因 scratch 不够而 fail-closed 的用例 + 退化门；
  ⑤ 尾部的机制证据断言改成「探针 id=5 必须在 c4 用例上真命中」。

用法： python -B build\v2056_gate\mk_test_v2056.py
       python -B build\v2056_gate\test_v2056.py
"""
import io
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
SRC = os.path.join(ROOT, 'build', 'v2051_csr', 'test_v2051.py')
DST = os.path.join(HERE, 'test_v2056.py')

with io.open(SRC, encoding='utf-8', newline='') as f:
    txt = f.read()

HEAD = '''# =====================================================================
# [v2056] 2D 光环零排序 CSR `bn=40` 40 线程真同步门禁（B 列 = v2056-csr-halo2d）
#   机械生成自 build/v2051_csr/test_v2051.py（见 build/v2056_gate/mk_test_v2056.py），
#   只换包名/输出目录/CASES/探针汇总行/机制证据断言。
#   本包两处改动：
#     ① `RadiusGlobalCSR` 阶段 5 的 `cB/cE` 用真实实格数 `S`（父包用静态 `C` ⇒ 分到不存在的格空转）；
#     ② DD==2 的 2D 光环：padded 3×3 邻域计数 → 每点写 9 邻格 ⇒ 池天然 j 升序 ⇒ 阶段 5 零排序
#        （`spOK=true`、不跑 `RadiusSortPoolG`/`RadiusSortCalib`/96-lane 小排序，3 条连续 DMA）。
#        超密格（`al64 > pcap`）走光环顺序标量扫 + 满 K 即 break。
#   判据（缺一不 PASS，与父包逐字相同）：A/B 逐字节相同 + 40/40 `ok` + `sum(nq)==m`
#     + `unwritten==0` + 排序桩 `viol==0` + 新臂执行证据（探针 id=5 > 0）。
# =====================================================================
""" [v2056] 40 线程真同步对拍（`bn=40` = 判题 ms 拓扑）：2D 光环零排序 + 实格数分区。

为什么必须另跑这一道：`_suite_vec` 全跑 `bn=1`，而 `RadiusGlobalCSR` 第一行就是
`if (a.seg || a.bn != 40) return false;` ⇒ 新臂一次都不跑（AGENTS §0.5 ⑳）。

两列：
  A 列 = 不定义 `RADIUS_HAVE_VEC`（出厂标量链，`bn=1` 全量）⇒ golden
  B 列 = 定义 `RADIUS_HAVE_VEC` + **线程私有 shim**（40 份假 UB ≈ 7.7 MB）⇒ 40 线程真同步

用法： python -B build\\v2056_gate\\test_v2056.py
"""
'''


def sub1(pat, rep, n=1):
    global txt
    c = txt.count(pat)
    if c != n:
        raise SystemExit('锚点命中 %d 次（要求 %d）: %r' % (c, n, pat[:80]))
    txt = txt.replace(pat, rep)


# ---- ① 头部注释/文档串整段重写 ----
_i = txt.index('# ==========')
_j = txt.index('import importlib.util')
txt = txt[:_i] + HEAD + txt[_j:]

# ---- ② 包名 / 输出目录 ----
sub1("PKG = 'v2051-csr-top12'", "PKG = 'v2056-csr-halo2d'")
sub1("OUTD = os.path.join(HERE, '_csr40')", "OUTD = os.path.join(HERE, '_out')")

# ---- ③ 探针汇总行加 halo= ----
sub1('''        std::printf("PROBE spok=%lld nosok=%lld batch=%lld qs=%lld qsok=%lld qsfb=%lld used_spOK:",
                    pb[2], pb[1], pb[3], pb[6], pb[7], pb[4]);''',
     '''        std::printf("PROBE spok=%lld nosok=%lld batch=%lld qs=%lld qsok=%lld qsfb=%lld halo=%lld used_spOK:",
                    pb[2], pb[1], pb[3], pb[6], pb[7], pb[4], pb[5]);''')

# ---- ③b 探针 id=5 也进 64-lane 分桶（用来看光环池长的**量级**，本包新臂的唯一读数）----
sub1("    if (id == 1) { ++g_pbu[bk]; } else if (id == 2) { ++g_pbs[bk]; }",
     "    if (id == 1) { ++g_pbu[bk]; } else if (id == 2 || id == 5) { ++g_pbs[bk]; }")

# ---- ④ CASES ----
CASES = '''CASES = [
    #   name                     n       m     d  k     r     f16 ign same hot hit
    # ---- ① c4 真形状（D=2 n=20480 k=64）：光环主战场 ----
    ('halo-c4-real',        20480, 22272,  2, 64,  0.126, 0,  0,  0,  0, 1),  # ★判题 c4 形状（稀疏 10~20%）
    ('halo-c4-r012-d2',     20480,  8192,  2, 64,  0.12,  0,  0,  0,  0, 1),  # ★同密度小 m（快速回归）
    ('halo-c4-ign-d2',      16384,  8192,  2, 64,  0.15,  0,  1,  1,  0, 1),  # ★ignSame + 同集（罚项路）
    ('halo-c4-med-d2',      20480,  4096,  2, 64,  0.35,  0,  0,  0,  0, 1),  # ★中密：al64 跨 512~2048
    ('halo-c4-r005-d2',     20480,  6144,  2, 64,  0.05,  0,  0,  0,  0, 1),  # ★极稀疏：池常 < 64（spOK 仍真）
    ('halo-c4-gp1360',      20480,  8192,  2, 64,  0.04,  0,  0,  0,  0, 1),  # ★gx=32 ⇒ gxa=40, gp=1360 > 1280（spB 别名 qAcc 雷区）
    ('halo-c4-pool-d2',     20480,  6144,  2, 64,  0.50,  0,  0,  0,  0, 1),  # ★超密：池 > pcap ⇒ 光环标量扫
    ('halo-c4-hot-d2',      20480,  6144,  2, 64,  0.12,  0,  0,  0,  1, 1),  # ★hot 聚簇（一个超挤格）
    ('halo-c4-k512-d2',     16384,  4096,  2, 512, 0.30,  0,  0,  0,  0, 1),  # ★kk8=512 ⇒ rowB=4
    # ---- ② c5 回归（D=3 n=57344 k=64）：光环必须完全关闭 ----
    ('c5-d3-f16-n57k',      57344,  5376,  3, 64,  0.10,  1,  0,  0,  0, 1),  # ★判题 c5 fp16
    ('c5-d3-f32-n57k',      57344,  5376,  3, 64,  0.10,  0,  0,  0,  0, 1),  # ★判题 c5 fp32
    ('d3-k128',              8192,  2048,  3, 128, 0.20,  1,  0,  0,  0, 1),  # ★D=3 小形状回归
    # ---- ③ fail-closed：光环 scratch 放不下 ⇒ 退回父包布局，输出必须逐字节不变 ----
    ('nofit-n20k-m2k',      20480,  2048,  2, 64,  0.12,  0,  0,  0,  0, 1),  # ★9n 槽位装不进 m*k*8
    # ---- ④ 退化 / 越界门必须无损退回 ----
    ('r0-allminus',          4096,  1024,  2, 64,  0.00,  0,  0,  0,  0, 0),  # r=0 ⇒ 入场门回退
    ('degenerate-bigr',      4096,  1024,  2, 64,  8.00,  0,  0,  0,  0, 0),  # gn<=2 ⇒ 一致回退
    ('k2048-d3-degrade',    16384,  4096,  3, 2048, 0.10,  1,  0,  0,  0, 0),  # k 越界门必须无损退回
]
'''
_a = txt.index('CASES = [')
_b = txt.index('def main():')
txt = txt[:_a] + CASES + '\n\n\n' + txt[_b:]

# ---- ⑤ HALO 计数 + 机制证据 ----
sub1("    QSCELL = {}; QSSORT = {}; QSFB = {}", "    QSCELL = {}; QSSORT = {}; QSFB = {}; HALO = {}")
sub1("""        mpr = re.search(r'PROBE spok=(\\d+) nosok=(\\d+) batch=(\\d+)', note[1])""",
     """        mpr = re.search(r'PROBE spok=(\\d+) nosok=(\\d+) batch=(\\d+)', note[1])
        mhl = re.search(r'halo=(\\d+)', note[1])
        if mhl is not None:
            HALO[name] = int(mhl.group(1))""")

_o = txt.index('def main():\n    exeA = compose(False, \'A\')')
txt = (txt[:_o] + '''def main():
    global CASES
    if len(sys.argv) > 1:                      # [v2056] 调试用：`python test_v2056.py halo-c4-r012` 只跑匹配的用例
        CASES = [c for c in CASES if any(t in c[0] for t in sys.argv[1:])]
        print('  [筛选] %d 个用例: %s' % (len(CASES), ', '.join(c[0] for c in CASES)))
    exeA = compose(False, 'A')''' + txt[_o + len('def main():\n    exeA = compose(False, \'A\')'):])
_p = txt.index('    if bad == 0:')
txt = txt[:_p] + '''    if bad == 0:
        # ---- [v2056] 新臂执行证据：探针 id=5 = 真进光环路的格数（40 核合计）----
        H1 = HALO.get('halo-c4-real', 0)
        H2 = HALO.get('halo-c4-ign-d2', 0)
        H3 = HALO.get('halo-c4-pool-d2', 0)
        H4 = HALO.get('halo-c4-r005-d2', 0)
        H5 = HALO.get('halo-c4-gp1360', 0)
        print('  光环执行证据：探针 id5 命中格数 = c4-real %d / c4-ign %d / c4-pool(超密) %d / c4-r005 %d / c4-gp1360 %d'
              % (H1, H2, H3, H4, H5))
        if H1 <= 0 or H4 <= 0:
            bad += 1
            print('  FAIL：光环分支在 c4 用例上零命中（`useHalo2D` 没真跑 ⇒ 本包等于没写）')
        if H5 <= 0:
            bad += 1
            print('  FAIL：gp=1360（gxa=40, 32x32 网格）档没进光环 ⇒ spB 别名雷区零覆盖')
        if H3 <= 0:
            bad += 1
            print('  FAIL：超密格（al64 > pcap）一次都没进过光环标量扫')
        for _n in ('c5-d3-f16-n57k', 'c5-d3-f32-n57k', 'nofit-n20k-m2k'):
            if HALO.get(_n, -1) != 0:
                bad += 1
                print('  FAIL：%s 不该进光环（%r），fail-closed 失效' % (_n, HALO.get(_n)))
        print('RESULT: PASS   (%d 个用例：40 线程真同步 A/B 逐字节相同 + 全 ok + 光环真跑)'
              % len(CASES))
    else:
        print('RESULT: FAIL   (%d/%d 用例不通过)' % (bad, len(CASES)))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
'''

with io.open(DST, 'w', encoding='utf-8', newline='\n') as f:
    f.write(txt)
print('wrote %s  %d B' % (DST, len(txt.encode('utf-8'))))
