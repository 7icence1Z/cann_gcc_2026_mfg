# -*- coding: utf-8 -*-
"""把 runner.py 从"v336 零复核臂"改成"v340 网格 GatherMask 臂"的对拍口径。"""
import io

P = "runner.py"


def rep(src, old, new, tag):
    n = src.count(old)
    if n != 1:
        raise SystemExit("锚点 %s 命中 %d 次，拒绝改" % (tag, n))
    return src.replace(old, new)


src = io.open(P, "r", encoding="utf-8").read()

src = rep(src,
          "    1: os.path.join(ROOT, 'ops', 'radius', 'v336-norecheck', 'op_kernel', 'radius.cpp'),\n"
          "    2: os.path.join(ROOT, 'ops', 'radius', 'v328-vecgate-fp16', 'op_kernel', 'radius.cpp'),",
          "    1: os.path.join(ROOT, 'ops', 'radius', 'v340-gridgm', 'op_kernel', 'radius.cpp'),\n"
          "    2: os.path.join(ROOT, 'ops', 'radius', 'v332-gridtile-fp32', 'op_kernel', 'radius.cpp'),",
          "PKG")

src = rep(src, "CH = {(1, 2): 9216, (1, 3): 7680, (0, 2): 6656, (0, 3): 5248}   # NrcCfg<DD>::CH（按 plane）\n"
               "OLD_CH = 1024                # v328 的 VEC_CH",
          "CH = {(1, 2): 8192, (1, 3): 6912, (0, 2): 6144, (0, 3): 4864}   # GrdChunk<DD>::NB（按 plane / DD）\n"
          "OLD_CH = 2048                # v332 的 GRID_NB", "CH")

src = rep(src, "    (0, 1, 'B + 位序反向', 'SAME'),",
          "    (0, 1, 'B + 位序反向', 'SAME'),\n"
          "    (0, 2, 'B + 位序被打乱 ⇒ 同样必须原样退回 v332', 'FALLBACK'),", "SWEEP")

src = rep(src, "        for pre in ('NRC ', 'SYN ', 'RED ', 'HIS ', 'UBT ', 'FPT '):",
          "        for pre in ('NRC ', 'SYN ', 'RED ', 'HIS ', 'UBT ', 'FPT ', 'GMK '):", "parse")

src = rep(src,
          "def exe_for(col, hyp=H_CANON):\n    key = (col, hyp)",
          "def exe_for(col, hyp=H_CANON, plane=1):\n    key = (col, hyp, plane)", "exe1")

src = rep(src,
          "    dfs = ['-DNRC_H1=%d' % hyp[0], '-DNRC_H2=%d' % hyp[1], '-DNRC_H3=%d' % hyp[2],\n"
          "           '-DNRC_H4=%d' % hyp[3], '-DNRC_H5=%d' % hyp[4]]\n"
          "    tag = 'c%d_%d%d%d%d%d' % ((col,) + tuple(hyp))",
          "    dfs = ['-DNRC_H1=%d' % hyp[0], '-DNRC_H2=%d' % hyp[1], '-DNRC_H3=%d' % hyp[2],\n"
          "           '-DNRC_H4=%d' % hyp[3], '-DNRC_H5=%d' % hyp[4], '-DNRC_H6=%d' % hyp[5],\n"
          "           '-DNRC_GM_PLANE=%d' % plane]\n"
          "    tag = 'c%d_%d%d%d%d%d%d_p%d' % ((col,) + tuple(hyp) + (plane,))", "exe2")

src = rep(src,
          "def out_of(col, name, c, bn=1, hyp=H_CANON, probe=0):\n"
          "    key = (col, name, bn, hyp, probe)",
          "def out_of(col, name, c, bn=1, hyp=H_CANON, probe=0, plane=1):\n"
          "    key = (col, name, bn, hyp, probe, plane)", "out1")

src = rep(src, "    ex = exe_for(col, hyp)\n"
               "    fn = os.path.join(OUTD, '%s.c%d.b%d.p%d.%d%d%d%d%d.txt'\n"
               "                      % (name, col, bn, probe, hyp[0], hyp[1], hyp[2], hyp[3], hyp[4]))",
          "    ex = exe_for(col, hyp, plane)\n"
          "    fn = os.path.join(OUTD, '%s.c%d.b%d.p%d.%d%d%d%d%d%d.pl%d.txt'\n"
          "                      % (name, col, bn, probe, hyp[0], hyp[1], hyp[2], hyp[3], hyp[4],\n"
          "                         hyp[5], plane))", "out2")

src = rep(src,
          "def has_vec(st):\n"
          "    # 进向量臂必经 DataCopy + Gather ⇒ dcCalls>=1 且 gath>=2；标量路径两者都是 0\n"
          "    return st.get('dcCalls', 0) >= 1 and st.get('gath', 0) >= 2",
          "def has_vec(st, plane=1):\n"
          "    # v340A：strided DataCopyPad（dcp>=1）+ CompareScalar/GatherMask（gmask>=1），无 Gather；\n"
          "    # v340B：DataCopy(dcCalls>=1) + Gather(gath>=2) + 同一套 gmask；v332：DataCopy + Gather。\n"
          "    return ((st.get('dcCalls', 0) + st.get('dcp', 0)) >= 1\n"
          "            and (st.get('gmask', 0) >= 1 or st.get('gath', 0) >= 2))", "hasvec")

src = rep(src, "    log('[norecheck] v336-norecheck 整文件编译 / 伪 UB / 伪向量 API —— 与 v325 标量输出逐字节对拍')",
          "    log('[gridgm] v340-gridgm 整文件编译 / 伪 UB / 伪向量 API —— 与 v325 标量输出逐字节对拍')\n"
          "    log('[gridgm] 列：col0 = v325 标量 oracle、col1 = v340（新臂）、col2 = v332（现基线 / 退路）')",
          "hdr")

src = rep(src, "        '向量臂真跑到（dcCalls>=1 且 gath>=2）的 %d 条。'",
          "        '向量臂真跑到的 %d 条（判据见 has_vec）。'", "hdr2")

src = rep(src, "    log('主矩阵（假设档 = canonical：H1:COUNT / H2:LOW64 / H3:Max2槽 / H4:BYTE / H5:Sum8槽），bn=1')",
          "    log('主矩阵（掩码位序 H6 = 0 = LSB-first；平面档 plane = A = 1），bn=1')", "hdr3")

src = rep(src, "        'case', 'n', 'm', 'D', 'K', 'ign', 'dtype', 'vs_oracle', 'vs_v328', 'vec?', 'get', 'recheck'))",
          "        'case', 'n', 'm', 'D', 'K', 'ign', 'dtype', 'vs_oracle', 'vs_v332', 'vec?', 'get', 'gmask'))",
          "hdr4")

src = rep(src, "    log('主矩阵：%d 条用例 ⇒ 与 oracle 的反例 %d 条；与 v328 的反例 %d 条；'",
          "    log('主矩阵：%d 条用例 ⇒ 与 oracle 的反例 %d 条；与 v332 的反例 %d 条；'", "hdr5")

src = rep(src, "    if bad_b:\n        log('  ⚠ vs v328 反例：' + ' '.join(bad_b))",
          "    if bad_b:\n        log('  ⚠ vs v332 反例：' + ' '.join(bad_b))", "hdr6")

src = rep(src, "        rk = sn.get('h1', 0) + 64 * sn.get('h2', 0)",
          "        rk = sn.get('gmask', 0)", "rk")

NEW_TAIL = '''    # ---- 方案矩阵（plane × 掩码位序）----
    if not smoke:
        log('')
        log('-' * 116)
        log('方案矩阵：plane（A 平面直取 / B 交织 + Gather 拆平面）× 掩码位序（LSB / 反向 / 打乱）')
        log('  判据 SAME = 与 oracle 逐字节相同（探针验过、位序对得上、零标量复核）')
        log('       FALLBACK = 探针拒识 ⇒ 与 v332 逐字节相同（一个字节都不改地退回老路）')
        log('-' * 116)
        sens = [x for x in cases if x[0] in
                {'n6145-d3-k8', 'dense-d2-n4097-m33-k8', 'sat-k128-d2-n8192',
                 'n131071-d2-k8-m8', 'ign-on-d2-n4097', 'nohit-d2-n4097-m257',
                 'k128-n4097-d3', 'tailhit-d2-n8193', 'n8192-d2-k8', 'n257-d3-k8'}]
        log('  敏感子集 %d 条：%s' % (len(sens), ', '.join(x[0] for x in sens)))
        log('')
        log('%-10s %-46s %-11s %-11s %s' % ('A/B+H6', '说明', 'vs_oracle', 'vs_v332', '结论'))
        badh = 0
        for plane, h6, why, exp in PLANE_SWEEP:
            hyp = (0, 0, 0, 0, 2, h6)
            no, nold, nvec = 0, 0, 0
            for name, c in sens:
                ro, _, _ = out_of(0, name, c)
                rn, sn, _ = out_of(1, name, c, hyp=hyp, plane=plane)
                rb, _, _ = out_of(2, name, c, hyp=hyp, plane=plane)
                if cmp_bytes(ro, rn) == 'OK':
                    no += 1
                if cmp_bytes(rb, rn) == 'OK':
                    nold += 1
                if has_vec(sn, plane):
                    nvec += 1
            if exp == 'SAME':
                got = 'SAME' if no == len(sens) else 'FAIL'
            else:
                got = 'FALLBACK' if nold == len(sens) else 'FAIL'
            if got != exp:
                badh += 1
            log('%-10s %-46s %-11s %-11s %s%s' % (
                'P%d/H6=%d' % (plane, h6), why, '%d/%d' % (no, len(sens)),
                '%d/%d' % (nold, len(sens)), got, '' if got == exp else '  <== 与预期不符'))
        log('')
        log('方案矩阵：%d 档 × %d 条 ⇒ 与预期不符 %d 档。' % (len(PLANE_SWEEP), len(sens), badh))

    # ---- 记账（NOTES §4）----
    log('')
    log('-' * 116)
    log('每 (query, chunk) 的 API 调用账（v340 = 零标量复核：整块稠密扫 + 位压缩 + 压缩下标）')
    log('  pairs 用**实测**的 CompareScalar 次数（= 真跑了几次 (query,chunk)），不是估算；')
    log('  探针的一次性开销（位序探针 + DMA 自检，共 ~12 次调用）留在总数里，属噪声级。')
    log('-' * 116)
    led = [x for x in cases if x[0] in ('n131071-d2-k8-m8', 'n4097-d2-k8',
                                        'n6144-d3-k8', 'sparse-n131071-d3-k8-m4')]
    for name, c in led:
        d = c.x.shape[1]
        npt = c.x.shape[0] * c.y.shape[0]
        log('')
        log('  case %s   (n=%d, m=%d, d=%d, K=%d, r=%.2f)'
            % (name, c.x.shape[0], c.y.shape[0], d, c.k, float(c.r)))
        log('    %-6s %5s %8s | %6s %6s %6s %6s %6s %6s %6s | %7s %9s'
            % ('arm', 'NB', 'pairs', 'dcp', 'cmp', 'gmk', 'get', 'set', 'sync', 'bar',
               'sel/pt', 'npt'))
        for col, plane in ((2, 1), (1, 1), (1, 0)):
            _, st, _ = out_of(col, name, c, plane=plane)
            nb = OLD_CH if col == 2 else CH.get((plane, d), 8192)
            if col == 1:
                pairs = st.get('cmp', 0)
            else:
                pairs = st.get('dcCalls', 0) * min(c.y.shape[0], 512)
            if pairs <= 0:
                pairs = 1
            f = float(pairs)
            log('    %-6s %5d %8d | %6.2f %6.2f %6.2f %6.2f %6.2f %6.2f %6.2f | %7.3f %9d'
                % ('v332' if col == 2 else ('v340A' if plane else 'v340B'), nb, pairs,
                   (st.get('dcCalls', 0) + st.get('dcp', 0)) / f, st.get('cmp', 0) / f,
                   st.get('gmask', 0) / f, st.get('get', 0) / f, st.get('set', 0) / f,
                   (st.get('sf', 0) + st.get('wait', 0)) / f, st.get('bar', 0) / f,
                   st.get('sel', 0) / max(1.0, f), npt))
    log('')
    log('  v332 的 pairs = 块数 × 查询数（上界：已填满 K 的查询会提前退出）；它的 dcp/cmp/gmk 列展示'
        '「整块搬 + Gather 拆平面 + 0 次位压缩」，对照 v340 把 27 格枚举 + 每点 3 次 GetValue 换成了什么。')
    log('  「sel/pt」= 平均每个 (query,chunk) 压缩出多少命中下标（≈ p·NB ⇒ p≈20% 时该列 ≈ 0.2·NB）。')

    log('')
    log('UB 足迹（伪 UB 的地址账，见 nrc_shim.h 的 g_ub_max）：')
    for name, c in led:
        for col, plane in ((2, 1), (1, 1), (1, 0)):
            _, st, _ = out_of(col, name, c, plane=plane)
            log('  %-26s %-6s ubMax = %7d B  (%.1f%% of 196608)'
                % (name, 'v332' if col == 2 else ('v340A' if plane else 'v340B'),
                   st.get('ubMax', 0), 100.0 * st.get('ubMax', 0) / 196608.0))

'''

iA = src.find("    # ---- 假设矩阵 ----")
iB = src.find("    log('')\n    log('边界（老实说）")
if iA < 0 or iB < 0 or iB < iA:
    raise SystemExit("主表锚点找不到 iA=%d iB=%d" % (iA, iB))
src = src[:iA] + NEW_TAIL + src[iB:]

io.open(P, "w", encoding="utf-8", newline="\n").write(src)
print("PATCH OK")
