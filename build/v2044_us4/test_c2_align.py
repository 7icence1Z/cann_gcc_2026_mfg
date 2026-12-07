# -*- coding: utf-8 -*-
"""`v2044-us4-c2fix` 的 **c2 环序臂 32 B 对齐 / 容量 扫描门禁**（本包新增，不是冻结件）。

为什么必须单造这道门（AGENTS §4 第 1 条 + `FACTS.md` §12.26 两条律）：
  1. 本地所有 shim（`build/research/2dtile/shim2dt.h`、`build/hostwin/stub/**`）**不实现任何对齐规则**
     ⇒ `v2042-combo-t2` 的 c2 **本地五门全绿、真机 `ACL error 507015`**。
  2. 真机 32 B 规则的合法域（实测定理，不是经验）：
     * 无 Pad 的 `DataCopy`：**基址与长度都必须 32 B 对齐**（GM 与 UB 两侧都是）；
     * `DataCopyPad` **UB→GM（写）**：基址、`blockLen`、行跨步都必须 32 B 对齐；
     * `DataCopyPad` **GM→UB（读）**：基址/长度**不必**对齐（父包的 y 读取就靠这条，8/8 Pass 已证）；
     * 向量 op（`Adds`/`Muls`/`Mins`/`Cast`/`GatherMask`/`Duplicate`）的 **UB 偏移**必须 32 B 对齐；
       长度按 32 B 粒度落盘（不按 `calCount` 截断）。
⇒ 本脚本把环序臂**所有派生量**用 Python 重算一遍（与 kernel 逐式对应，Part 0 校验锚点），
   对**每一个**会落到 GM/UB 的偏移做**严格 32 B 断言**；不满足的组合必须走 decline（一个字节都不写）。

用法：
    python -X utf8 -B build/v2044_us4/test_c2_align.py            # 纯静态扫描（秒级）
    python -X utf8 -B build/v2044_us4/test_c2_align.py --probe     # ＋ 冻结套件 A==B ＋ 环序臂触发计数
"""
import io
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
PKG = os.path.join(ROOT, 'ops', 'radius', 'v2044-us4-c2fix')
KSRC = os.path.join(PKG, 'op_kernel', 'radius.cpp')

DD = 2                      # 环序臂只开 D=2（`rot = rbRot>0 && DD==2 && !FP16`）
NB = 2048                   # `NB`（UB lane 容量）
YN = 384                    # y 批缓冲 float 容量（`oYDC` = 1536 B）
GRID_FAR = 3.0e38

ERR = []
NCHK = [0]
CASES = {'engage': 0, 'decline': 0}
DECL = {}


def ck(cond, tag, detail=''):
    NCHK[0] += 1
    if not cond:
        ERR.append('%s %s' % (tag, detail))
        if len(ERR) <= 12:
            print('   E %s %s' % (tag, detail))


def align32(tag, what, byte_off, byte_len=None):
    """严格 32 B 断言：偏移（必）与长度（若有）都是 32 的整数倍。"""
    ck(byte_off % 32 == 0, tag, '%s 偏移 %d B 非 32 B 倍数' % (what, byte_off))
    if byte_len is not None:
        ck(byte_len % 32 == 0, tag, '%s 长度 %d B 非 32 B 倍数' % (what, byte_len))


def decl(tag, why):
    DECL[tag] = DECL.get(tag, 0) + 1


# =====================================================================
# Part 0 · 源码锚点：确认 Part 1/2/3 的模型与 kernel 逐式一致（防模型漂移）
# =====================================================================
def part0_source_anchors():
    src = io.open(KSRC, encoding='utf-8', newline='').read()
    need = [
        # Bug #1 的运行期闸（本包唯一修法：拒，不改 DataCopyPad）
        'if (rbR > 0 && ((rbR * (int64_t)DD) & (int64_t)7) != 0) { return false; }',
        # Bug #2：gap 按 8 个点（= 8*DD 个 float）对齐
        '? (uint32_t)((((nSufR * (int64_t)DD) + (int64_t)(8 * DD - 1))',
        '& ~(int64_t)(8 * DD - 1)) - nSufR * (int64_t)DD) : 0u;',
        # 两段连续 DMA 的段长公式与 `pL*DD == sa8` 的落点一致
        'const uint32_t padp = 8u * (uint32_t)DD;',
        'const uint32_t sa8 = (sa + padp - 1u) & ~(padp - 1u);',
        'DataCopy(raw,         gx[(uint32_t)(rbR * (int64_t)DD)], sa8);',
        'DataCopy(raw[sa8],    gx,                                 pb8);',
        # 恒等表：两处 `Adds` 的基址 = 0 与 pL
        'Adds(ixf, ixf, (float)(int32_t)rbR, (int32_t)sf8);',
        'Adds(ixf[pLu], ixf[pLu], (float)(int32_t)(0 - (int32_t)pLu),',
        'const int64_t  pL  = nSufR + (int64_t)(gapR / (uint32_t)DD);',
        # 写端三支的闸
        'const bool seamBad = ((((uint64_t)(uintptr_t)p0) & 63u) != 0u) ||',
        'const bool rowW = (kk8 != kk) && ((kk & 3u) == 0u) && seamBad;',
        'if (seamBad && !rowW) { return false; }',
        'const uint32_t nkb = (uint32_t)(kk * 8);',
        'gr0.SetGlobalBuffer(p0 + (int64_t)r * kk);',
        'DataCopyPad(gr0, o0l[(uint32_t)((int64_t)r * kk8)], {1, nkb, 0, 0, 0});',
        'const uint32_t nbytes = (uint32_t)(tot8 * 8);',
        # 多批臂的分块与环序起点
        'const int64_t cap = ((1024 / kk) < 16) ? (1024 / kk) : 16;',
        'const int64_t xb = (b < a.bx) ? b : (a.bx - 1);',
        'const int64_t rb = a.px[xb];',
        'if (!RadiusSmallDirect<DD, FP16>(ax, s, s + t, a0, b0, a1, b1, true, rb)) {',
        # 每批向量 op 的基址只用 `t*as`（与环序无关）
        'const int32_t asw = (int32_t)as;',
        'Adds(d2[t * asw], c0, -yy0[t], al);',
        'CompareScalar(mk8, d2[t * asw], a.r2, CMPMODE::LE, al);',
        # 段步长 = al 上取整到 256（掩码字偏移 32 B 的来源）
        'const uint32_t as  = (al + 255u) & ~255u;',
    ]
    for s in need:
        # `xb`/`rb` 两行在 `RadiusRunSegVecF32` 等臂里也有同式复本（≥1 即可，比"逐字节同式"更宽松）
        ck(src.count(s) >= 1 if s.startswith('const int64_t xb')
           or s.startswith('const int64_t rb') else src.count(s) == 1,
           'P0', '源码锚点缺失/重复(%d): %r' % (src.count(s), s[:70]))
    print('Part 0 · 源码锚点 %d 条 …… %s' % (len(need), 'OK' if not ERR else 'FAIL'))


# =====================================================================
# Part 1 · 读段（环序装载）：`n` × `rbR` 全扫，含 `rbR % 8 ∈ {0..7}`
# =====================================================================
def ceil_div(a, b):
    return (a + b - 1) // b


def ring_model(n, rbR_in):
    """复刻 kernel 的环序派生量；返回 None = decline。"""
    rot_ok = rbR_in > 0                       # `rbRot > 0`（D=2 ∧ !FP16 已由编译期保证）
    rbR = rbR_in if (rot_ok and rbR_in < n) else 0
    if rbR > 0 and n > 2032:
        return None, 'n>2032'
    if rbR > 0 and ((rbR * DD) & 7) != 0:      # ← Bug #1 的闸
        return None, 'rbR*DD 非 32B'
    nSufR = n - rbR
    pad = 8 * DD
    sa = nSufR * DD
    sa8 = ((sa + pad - 1) // pad) * pad
    gapR = sa8 - sa
    pL = nSufR + gapR // DD
    pb8 = ((rbR * DD + 7) // 8) * 8
    nvu = nSufR + gapR // DD + rbR if rbR > 0 else n
    al = ceil_div(nvu, 64) * 64
    return dict(rbR=rbR, nSufR=nSufR, sa=sa, sa8=sa8, gapR=gapR, pL=pL,
                pb8=pb8, nvu=nvu, al=al), ''


def part1_read_leg():
    ns = [64, 65, 66, 100, 127, 128, 129, 130, 448, 449, 450, 511, 512, 1023,
          1024, 1025, 1026, 2030, 2031, 2032, 2033, 2047, 2048]
    rbs = list(range(0, 25)) + [31, 32, 63, 64, 65, 100, 111, 112, 113, 127,
                                128, 200, 224, 225, 447, 448, 1023, 2016, 2031, 2032]
    seen_rb_res = set()
    seen_suf_res = set()
    decl_rb_res = set()
    for n in ns:
        for rbR_in in rbs:
            if rbR_in > n:
                continue
            m, why = ring_model(n, rbR_in)
            if m is None:
                CASES['decline'] += 1
                decl('P1 ' + why, 1)
                if why == 'rbR*DD 非 32B':
                    decl_rb_res.add(rbR_in % 8)
                continue
            CASES['engage'] += 1
            seen_rb_res.add(m['rbR'] % 8)
            seen_suf_res.add((m['nSufR'] * DD) % 8)
            tag = 'P1 n=%d rb=%d' % (n, rbR_in)
            if m['rbR'] == 0:
                # 未环序：单段 `DataCopy(raw, gx, nf8)`，与基线逐字节同
                nf8 = ceil_div(n * DD, 8) * 8
                align32(tag, 'plain-DataCopy GM 基址', 0, nf8 * 4)
                ck(m['nvu'] == n and m['al'] == ceil_div(n, 64) * 64, tag, '非环序派生量异常')
                ck(nf8 * 4 % 32 == 0, tag, 'nf8 非 32 B')
                continue
            # ① 后缀段：GM 基址 = rbR*DD 元素（闸已保证），UB 落点 0，长度 sa8
            align32(tag + ' 后缀', 'plain-DataCopy', m['rbR'] * DD * 4, m['sa8'] * 4)
            # ② 前缀段：GM 基址 0，UB 落点 sa8，长度 pb8
            align32(tag + ' 前缀', 'plain-DataCopy UB 落点', m['sa8'] * 4, m['pb8'] * 4)
            # ③ 两段在 UB 里必须首尾相接且不重叠（落点语义：raw[sa8] 紧跟槽位）
            ck(m['sa8'] >= m['sa'], tag, 'sa8 < sa（前缀覆盖后缀数据）')
            ck(m['gapR'] < 8 * DD, tag, 'gapR=%d ≥ %d' % (m['gapR'], 8 * DD))
            ck(m['gapR'] % DD == 0, tag, 'gapR 非 DD 倍数')
            # ④ 恒等表：`pL` 必须 32 B 对齐（v2040 的 507035 就在这条上）
            align32(tag + ' ixf', 'Adds(ixf[pL]) UB 偏移', m['pL'] * 4)
            ck(m['pL'] * DD == m['sa8'], tag, 'pL*DD=%d ≠ sa8=%d' % (m['pL'] * DD, m['sa8']))
            ck(m['pL'] % 8 == 0, tag, 'pL=%d 非 8 倍数' % m['pL'])
            ck(m['pL'] >= (m['nSufR'] & ~7), tag, 'pL=%d 与后缀表相撞' % m['pL'])
            # ⑤ 两处 Adds 的写界（`cnt` 按 8 上取整，32 B 粒度落盘）
            sf8 = m['nSufR'] & ~7
            align32(tag + ' ixf0', 'Adds(ixf) 偏移', 0, sf8 * 4)
            ck(sf8 <= NB, tag, 'sf8=%d > NB' % sf8)
            if m['pL'] < m['nvu']:
                cnt = ceil_div(m['nvu'] - m['pL'], 8) * 8
                ck(m['pL'] + cnt <= NB, tag, 'ixf 写界 %d+%d > %d' % (m['pL'], cnt, NB))
                align32(tag + ' ixf1', 'Adds(ixf[pL]) 长度', m['pL'] * 4, cnt * 4)
            # ⑥ 倍增建表：`sp` 全是 8 的倍数 ⇒ 基址 32 B；写界 ≤ NB
            sp = 8
            while sp < m['nvu']:
                align32(tag + ' dbl', 'Adds(ixf[sp]) 偏移', sp * 4)
                cnt = min(m['nvu'] - sp, sp)
                ck(sp + ceil_div(cnt, 8) * 8 <= NB, tag, '倍长写界越界 sp=%d' % sp)
                sp <<= 1
            # ⑦ 尾部投毒 / 解交错 / lane 容量
            ck(m['nvu'] <= n + 7, tag, 'nvu=%d > n+7=%d' % (m['nvu'], n + 7))
            ck(m['nvu'] <= 2039, tag, 'nvu=%d > 2039' % m['nvu'])
            ck(m['al'] <= NB, tag, 'al=%d > NB=%d' % (m['al'], NB))
            align32(tag + ' al', '每查询 UB 段步长', m['al'] * 4, m['al'] * 4)
            nvu8 = ceil_div(m['nvu'], 8) * 8
            ck(nvu8 <= m['al'], tag, 'nvu8=%d > al=%d' % (nvu8, m['al']))
            ck(nvu8 - m['nvu'] <= 7, tag, 'GatherMask 垃圾铺过 7 lane')
    # 覆盖度（**按定理写死，不是按观测放宽**）：
    #   闸 `(rbR*DD)%8 == 0` ⇒ 环序只可能在 `rbR % 4 == 0` 时进 ⇒ 合法余数集 = {0,4}；
    #   `nSufR*DD % 8` 随 `n mod 4` 走遍 {0,2,4,6}（gap 的 `pad = 8*DD` 才把 `pL` 抬成 8 的倍数）。
    ck(seen_rb_res == {0, 4}, 'P1', 'rbR%%8 合法余数 = %s（应为 {0,4}）' % sorted(seen_rb_res))
    ck(seen_suf_res == {0, 2, 4, 6}, 'P1', 'nSufR*DD%%8 覆盖 %s（应为 {0,2,4,6}）'
       % sorted(seen_suf_res))
    ck(decl_rb_res == {1, 2, 3, 5, 6, 7}, 'P1', '非法 rbR%%8 余数被拒的集合 = %s（应为 {1,2,3,5,6,7}）'
       % sorted(decl_rb_res))
    print('Part 1 · 读段 n×rbR 扫描：engage=%d decline=%d（rbR%%8 / nSufR*DD%%8 余数全覆盖）'
          % (CASES['engage'], CASES['decline']))


# =====================================================================
# Part 2 · 写段（落盘三支）：`kk` × `seamBad` 全扫
# =====================================================================
def part2_write_leg():
    kks = [1, 2, 3, 4, 5, 6, 7, 8, 9, 12, 13, 16, 17, 24, 25, 31, 32,
           33, 40, 48, 56, 63, 64]
    engaged = {'fastW': 0, 'rowW': 0, 'compact': 0, 'decline': 0}
    for kk in kks:
        for seam in (False, True):
            kk8 = ceil_div(kk, 8) * 8
            rowW = (kk8 != kk) and ((kk & 3) == 0) and seam
            tag = 'P2 kk=%d seam=%d' % (kk, int(seam))
            # 入口闸：`kk8 != kk ∧ seam ∧ ¬rowW` ⇒ 必须 decline（否则会走非法写）
            if kk8 != kk and seam and not rowW:
                engaged['decline'] += 1
                decl('P2 seam 但 kk%%4!=0', 1)
                ck((kk & 3) != 0, tag, 'decline 理由不成立')
                continue
            if kk8 == kk:
                engaged['fastW'] += 1
                # ① 支：`DataCopyPad(p0/p1, o0l, {1, tot8*8})`；p0/p1 由 64 B 闸保证
                for nq in (1, 2, 3, 4, 8, 16):
                    tot8 = nq * kk8
                    ck(tot8 <= 1024, tag, 'nq=%d tot8=%d > 1024' % (nq, tot8))
                    align32(tag + ' fastW', 'DataCopyPad UB→GM 长度', 0, tot8 * 8)
                    align32(tag + ' fastW', 'Cast(o0l) 偏移/长度', 0, tot8 * 4)
                ck(kk % 8 == 0, tag, 'kk8==kk 但 kk%8!=0')
                continue
            if rowW:
                engaged['rowW'] += 1
                nkb = kk * 8
                ck(kk % 4 == 0, tag, 'rowW 但 kk%4!=0')
                align32(tag + ' rowW', '每查询 DataCopyPad 长度', 0, nkb)
                for r in range(0, 17):
                    # GM 基址 = p0 + r*kk 元素 ⇒ `r*kk*8` 字节；UB 源 = o0l[r*kk8] ⇒ `r*kk8*4` 字节
                    align32(tag + ' rowW r=%d' % r, 'GM 基址', r * kk * 8, nkb)
                    align32(tag + ' rowW r=%d' % r, 'UB 源偏移', r * kk8 * 4)
                    ck((r + 1) * kk * 8 <= 1024 * 8, tag, '越写：r=%d' % r)
                # `rowW` 与 `kk8==kk` 互斥
                ck(kk8 != kk, tag, 'rowW 与 fastW 同时成立')
                continue
            # ② 支：压实落盘（64 B 接缝成立）
            engaged['compact'] += 1
            ck(not seam, tag, '② 支但 64 B 接缝不成立')
            for nq in (1, 2, 3, 4, 8, 16):
                gtot = nq * kk
                gdma = (gtot >> 2) << 2
                gdma8 = ceil_div(gdma, 8) * 8
                align32(tag + ' ②', 'DataCopyPad UB→GM 长度', 0, gdma * 8)
                ck(gdma <= gtot, tag, 'gdma 超 gtot')
                ck(gdma8 <= 1024, tag, 'gdma8=%d > 1024（o0l 容量）' % gdma8)
                ck(0 <= gtot - gdma <= 3, tag, '标量尾 %d > 3' % (gtot - gdma))
    print('Part 2 · 写段 kk×seam 扫描：fastW=%d rowW=%d 压实=%d decline=%d'
          % (engaged['fastW'], engaged['rowW'], engaged['compact'], engaged['decline']))
    ck(engaged['rowW'] > 0, 'P2', 'rowW 支一次都没被覆盖')
    ck(engaged['decline'] > 0, 'P2', '非法接缝 decline 一次都没被覆盖')


# =====================================================================
# Part 3 · 多批臂（`RadiusSmallDirectSeg`）分块 × y 批 DMA 容量
# =====================================================================
def part3_seg_batches():
    n, m = 448, 30
    px = [0, 224, 448]
    py = [0, 15, 30]
    bx, by = len(px) - 1, len(py) - 1
    c2cases = 0
    for kk in (1, 3, 4, 5, 7, 8, 12, 16, 17, 25, 32):
        cap = min(1024 // kk, 16)
        ck(cap >= 1, 'P3 kk=%d' % kk, 'cap=0')
        lo = 0
        while lo < by:
            mid = (lo + by) >> 1
            if py[mid] <= 0:
                lo = mid + 1
            else:
                break
        for b in range(by):
            qlo = max(py[b], 0)
            qhi = py[b + 1] if b + 1 < by else m
            qhi = min(qhi, m)
            if qlo >= qhi:
                continue
            xb = min(b, bx - 1)
            rb = px[xb]
            rmod, why = ring_model(n, rb)
            for s in range(qlo, qhi, cap):
                t = min(qhi - s, cap)
                tag = 'P3 b=%d s=%d t=%d kk=%d' % (b, s, t, kk)
                # 每块的 `nq` 必须吃得下：`kk8==kk` 支 `nq<=16`；否则 `tot8<=1024`
                kk8 = ceil_div(kk, 8) * 8
                ck(t <= 16, tag, 't=%d > 16' % t)
                ck(t * kk8 <= 1024, tag, 'tot8=%d > 1024' % (t * kk8))
                # y 批 DMA：GM 基址 = qs0*DD 元素、长度 nq*DD*esz。`DataCopyPad` **读**向不限对齐，
                #   但落点 UB（oYDC）要够长：ynd*4 <= YN*4 ⇒ yUb 才开，否则退回逐查询 `RadiusLoadPoint`。
                ynd = t * DD
                ck(ynd <= YN, tag, 'ynd=%d > YN=%d（本应被 yUb 闸拦住）' % (ynd, YN))
                ck(ynd >= 2, tag, 'ynd 太小')
                # 环序：`qs0` 不再保证 8 对齐 ⇒ 只靠 `rbR%4` 闸兜住 GM 基址（Bug #1）
                if rmod is not None and rmod['rbR'] > 0:
                    align32(tag + ' 环序', 'plain-DataCopy GM 基址',
                            rmod['rbR'] * DD * 4, rmod['sa8'] * 4)
                c2cases += 1
    print('Part 3 · 多批分块扫描：%d 个（批, 块, kk）组合' % c2cases)
    ck(c2cases > 0, 'P3', '没有组合被覆盖')


# =====================================================================
# Part 4 · 可选：冻结套件 A==B ＋ 环序臂触发计数（毒化探针）
# =====================================================================
def _run_suite(pkg):
    import subprocess
    suite = os.path.join(HERE, 'suite_c2ring.py')
    p = subprocess.run([sys.executable, '-X', 'utf8', '-B', suite, pkg],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    txt = (p.stdout or '') + (p.stderr or '')
    hits = set()
    for l in txt.splitlines():
        if 'REF==B==T: False' in l:
            hits.add(l.split('bn=')[0].strip())
    res = [l.strip() for l in txt.splitlines() if 'RESULT' in l]
    return p.returncode, (res[-1] if res else '(no RESULT)'), hits


def part4_probe():
    print('Part 4a · 扩表后的 µs 三列套件（111 次对拍）· v2044-us4-c2fix ……')
    rc, res, hits = _run_suite('v2044-us4-c2fix')
    print('   ' + res)
    ck(rc == 0 and 'RESULT: PASS' in res, 'P4a', '111 次对拍不是全 PASS')
    ck(not hits, 'P4a', '有不一致用例：%s' % sorted(hits)[:5])

    print('Part 4b · 毒化探针（落盘点）⇒ 环序臂**真落盘**的用例 ……')
    rc_b, res_b, land = _run_suite(os.path.join(HERE, '_probe'))
    print('   ' + res_b)
    print('   落盘 %d 条：%s' % (len(land), ' '.join(sorted(land))))
    # ① 整块快路
    ck(any(n.startswith('seg:fullk') for n in land), 'P4b', '① 快路（kk%8==0 & fastW）零命中')
    # ② 压实落盘
    ck(any(n.startswith('c2ring-k12-compact') or n.startswith('us4-c2prof-ign-same')
           or n.startswith('c2ring-k17-compact') for n in land), 'P4b', '② 压实支零命中')
    # ③ 逐查询裁剪写
    ck(any(n.startswith('c2ring-k12-rowW') or n.startswith('c2ring-k4-rowW') for n in land),
       'P4b', '③ rowW 支零命中')
    # 反例：闸挡住的三类**必须**从不落盘
    for bad in ('c2ring-rb225-decline-b2-n449', 'c2ring-rb226-decline-b2-n450',
                'c2ring-n2048-decline-b2'):
        ck(bad not in land, 'P4b', '%s 竟然落盘了（闸失效）' % bad)

    print('Part 4c · 毒化探针（形状闸点）⇒ 臂**被考虑**的用例 ……')
    rc_e, res_e, ent = _run_suite(os.path.join(HERE, '_probe_entry'))
    print('   资格 %d 条 / 落盘 %d 条 ⇒ 形状合格但被内层 decline 掉的 %d 条'
          % (len(ent), len(land), len(ent - land)))
    ck(len(ent) > len(land), 'P4c', '资格集没有严格大于落盘集（探针没区分度）')


def main():
    part0_source_anchors()
    part1_read_leg()
    part2_write_leg()
    part3_seg_batches()
    if '--probe' in sys.argv:
        part4_probe()
    print()
    print('=' * 72)
    if ERR:
        print('RESULT: FAIL  (%d 处断言失败 / 共 %d 条断言)' % (len(ERR), NCHK[0]))
        for e in ERR[:40]:
            print('   E ' + e)
        if len(ERR) > 40:
            print('   ...（共 %d 条，只列前 40）' % len(ERR))
        return 1
    print('RESULT: PASS  (%d 条严格 32 B / 容量断言，0 失败)' % NCHK[0])
    if DECL:
        print('  decline 分类（每一类都是"一个字节都不写 ⇒ 回落基线"，不是失败）：')
        for k, v in sorted(DECL.items()):
            print('    %-28s %d' % (k, v))
    return 0


if __name__ == '__main__':
    sys.exit(main())
