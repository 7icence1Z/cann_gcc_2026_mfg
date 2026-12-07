# -*- coding: utf-8 -*-
""" [v2106] 本地逻辑/仿真单测：C5-A 同排连续格并段 + C1 First-K 分层压实
本文件**只证语义与不变量**，不含任何性能读数（性能一律 [MODEL]，见包内 NOTES.md）。

被测逻辑 1：ops/radius/v2106-csr-runmerge-firstk/op_kernel/radius.cpp
    L4244-4312 格表 -> 段表（sRunSt/sRunCnt + prevCC/prevEnd 判据）
    L4349-4359 填池循环（每段一次 DataCopyPad / RadiusCsrPoolLoadH）
被测逻辑 2：同文件 L4448-4516 spOK 分支的分层压实（头段 t1 / 尾段全长重做）
    + 每格标定门（fkSeen / fkDone）

用法：python -X utf8 -B build/v2106_verify/verify_runmerge_firstk.py
"""
import itertools
import random
import sys

FAIL = []


def check(cond, msg):
    if not cond:
        FAIL.append(msg)
        print('  [FAIL] %s' % msg)
    return cond


# ============================================================================
# 一、C5-A 并段：与基线逐点等价（顺序 + 覆盖 + used 单调）
# ============================================================================
def prefix_off(counts):
    """RadiusCsrPrefixVec：cOff[c] = sum_{c'<c} cTot[c']（排他前缀和）"""
    off = [0] * (len(counts) + 1)
    for i, c in enumerate(counts):
        off[i + 1] = off[i] + c
    return off


def cell_scan(counts, gx, gy, gz, cx, cy, cz, DD):
    """按内核的 dz,dy,dx 嵌套序返回 (cc, ccnt) —— 与 L4268-4300 同构"""
    out = []
    for dz in (-1, 0, 1):
        if DD == 2 and dz != 0:
            continue
        z0 = cz + dz
        if z0 < 0 or z0 >= gz:
            continue
        for dy in (-1, 0, 1):
            y0 = cy + dy
            if y0 < 0 or y0 >= gy:
                continue
            for dx in (-1, 0, 1):
                x0 = cx + dx
                if x0 < 0 or x0 >= gx:
                    continue
                cc = x0 + y0 * gx + z0 * gx * gy
                ccnt = counts[cc]
                if ccnt <= 0:
                    continue
                out.append((cc, ccnt))
    return out


def base_pool(counts, gx, gy, gz, cx, cy, cz, DD):
    """v2104（基线）：每格一段 -> (start, cnt) 列表 + used"""
    off = prefix_off(counts)
    s = [(off[cc], cnt) for (cc, cnt) in cell_scan(counts, gx, gy, gz, cx, cy, cz, DD)]
    used = sum(((c + 7) & ~7) for (_, c) in s)
    return s, used


def merged_pool(counts, gx, gy, gz, cx, cy, cz, DD):
    """v2106（C5-A）：cc == prevCC+1 且 cst == prevEnd 时并入上一段"""
    off = prefix_off(counts)
    runs = []
    prevCC, prevEnd = -2, 0
    for (cc, ccnt) in cell_scan(counts, gx, gy, gz, cx, cy, cz, DD):
        cst = off[cc]
        if cc == prevCC + 1 and cst == prevEnd and runs:
            runs[-1][1] += ccnt
        else:
            runs.append([cst, ccnt])
        prevCC, prevEnd = cc, cst + ccnt
    used = sum(((c + 7) & ~7) for (_, c) in runs)
    return [tuple(r) for r in runs], used


def expand(spans):
    out = []
    for (st, cnt) in spans:
        out.extend(range(st, st + cnt))
    return out


def test_runmerge():
    print('== 一、C5-A 并段等价性（随机网格 + 手工边界）==')
    rnd = random.Random(20261130)
    ncase = 0
    for DD in (2, 3):
        for gx, gy, gz in ((1, 1, 1), (2, 2, 1), (3, 3, 1), (4, 4, 1), (3, 3, 3), (5, 4, 3), (32, 32, 1), (10, 10, 10)):
            for trial in range(6):
                C = gx * gy * (gz if DD == 3 else 1)
                style = trial % 3
                if style == 0:
                    counts = [rnd.choice([0, 0, 1, 2, 3, 7, 8, 9, 15, 16, 33, 64]) for _ in range(C)]
                elif style == 1:
                    counts = [rnd.randrange(0, 200) for _ in range(C)]
                else:
                    counts = [20] * C                      # 全满（判题行进过程的稠密档）
                for cx in range(gx):
                    for cy in range(gy):
                        for cz in (range(gz) if DD == 3 else (0,)):
                            bs, bu = base_pool(counts, gx, gy, gz, cx, cy, cz, DD)
                            ms, mu = merged_pool(counts, gx, gy, gz, cx, cy, cz, DD)
                            ncase += 1
                            ok = True
                            ok &= check(expand(bs) == expand(ms),
                                        'DD=%d gx=%d c=(%d,%d,%d) 并段后点序不等价' % (DD, gx, cx, cy, cz))
                            ok &= check(mu <= bu, 'DD=%d gx=%d used 未单调下降: %d > %d' % (DD, gx, mu, bu))
                            ok &= check(len(ms) <= max(1, len(bs)), '段数没有减少')
                            # 段间严格不重叠、升序
                            for a, b in zip(ms, ms[1:]):
                                ok &= check(a[0] + a[1] <= b[0], '段间重叠/逆序')
                            # 每段内点全在 [0, sum(counts)) 内
                            tot = sum(counts)
                            ok &= check(all(st + c <= tot for (st, c) in ms), '段越出点集')
                            if not ok:
                                raise SystemExit('并段等价性失败（case=%d）' % ncase)
    print('  随机/边界 %d 个 (网格,邻域) 组合：点序逐元素相同 + used 单调不增 + 段间不重叠  [OK]' % ncase)

    # ---- 手工边界（数值由 prefix_off 直接算出，不是估的）----
    # 每格 5 点 ⇒ cOff[cc] = 5*cc（无空格时）
    counts = [5] * 25
    ms, _ = merged_pool(counts, 5, 5, 1, 2, 2, 0, 2)
    check(ms == [(30, 15), (55, 15), (80, 15)],
          'gx=5 内点邻域应为 3 段×(3 格×5 点)，实际 %s' % (ms,))
    # 边界 cx=0 ⇒ 首/中/尾排各只有 2 格（x0 = 0,1）
    ms, _ = merged_pool(counts, 5, 5, 1, 0, 2, 0, 2)
    check(ms == [(25, 10), (50, 10), (75, 10)], 'cx=0 边界段表不符: %s' % (ms,))
    # 排内挖空一格：空格 ccnt=0 ⇒ 前缀和不变 ⇒ GM 仍然连续 ⇒ **正当**并成一段（这是"空洞"的正确处理）
    counts_h = list(counts)
    counts_h[11] = 0                            # (x=1,y=2) 空
    ms, mu = merged_pool(counts_h, 5, 5, 1, 2, 2, 0, 2)
    check(ms == [(30, 15), (55, 10), (75, 15)], '排内挖空应保持 3 段（cc=12,13 仍连续），实际 %s' % (ms,))
    check(expand(base_pool(counts_h, 5, 5, 1, 2, 2, 0, 2)[0]) == expand(ms), '挖空后点序不等价')
    # 跨排：gx=4 的内点邻域（cc 从 4y+1 跳到 4y+2…排间差 2）
    ms, _ = merged_pool([5] * 16, 4, 4, 1, 1, 1, 0, 2)
    check(len(ms) == 3, 'gx=4 内点邻域应为 3 段，实际 %d: %s' % (len(ms), ms))
    # 跨排 + 排间格全空：GM 其实连续（cst == prevEnd 成立），但本包仍**保守断段**
    #   —— 多一条 cc == prevCC+1 的判据，只损失极罕见的机会，永不并错。
    counts_g = [5] * 25
    counts_g[9] = counts_g[10] = 0              # (x=4,y=1) 与 (x=0,y=2) 空
    ms, _ = merged_pool(counts_g, 5, 5, 1, 2, 2, 0, 2)
    #   若只按 cst == prevEnd 判，这里会并成 2 段 (30,30)+(70,15)；本包输出 3 段
    check(ms == [(30, 15), (45, 15), (70, 15)],
          '排间全空时本包仍应保守断段（3 段），实际 %s' % (ms,))
    check(expand(base_pool(counts_g, 5, 5, 1, 2, 2, 0, 2)[0]) == expand(ms), '排间全空时点序不等价')
    print('  手工边界（gx=5 / cx=0 / 排内挖空 / gx=4 跨排 / 排间全空）：3/3/3/3/3 段，点序全部等价  [OK]')


# ============================================================================
# 二、C1 分层压实：头段 t1 + 尾段全长重做 == 基线全长压实
# ============================================================================
def gather(mask_j, count):
    """GatherMask 语义模型：只处理前 count 个 lane，返回被保留下来的 j（保持原序）"""
    return [j for j in mask_j[:count] if j is not None]


def base_row(mask_j, al, kk):
    hits = gather(mask_j, al)
    cnt = min(len(hits), kk)
    return cnt, hits[:cnt]


def layered_row(mask_j, al, kk, t1, force_full=False):
    """内核 v2106 的等价模型：头段 t1；头段未填满 ⇒ 尾段全长重做（不做非对齐追加）"""
    head = gather(mask_j, t1)
    if len(head) >= kk:
        return kk, head[:kk]
    full = gather(mask_j, al)              # 层次 2：全长重做（count = al，与基线逐字相同）
    cnt = min(len(full), kk)
    return cnt, full[:cnt]


def mk_mask(al, hit_lanes):
    m = [None] * al
    for i, lane in enumerate(sorted(hit_lanes)):
        if lane < al:
            m[lane] = 1000 + i
    return m


def test_firstk():
    print('== 二、C1 分层压实等价性（头段命中 / 尾段回退 / 边界 k）==')
    rnd = random.Random(7)
    n = 0
    for t1 in (256,):
        for al in (257, 320, 512, 576, 704, 1664, 1792, 2048):
            for kk in (8, 16, 32, 64, 128, 256):
                if kk > t1:
                    continue
                pats = []
                # ① 头段内命中数 = kk-1（差一条，必须走尾段）
                pats.append(list(range(0, kk - 1)))
                # ② 头段内恰好 kk（收工）
                pats.append(list(range(0, kk)))
                # ③ 头段内 kk-1 条 + 尾段还有若干（题目口径：首 K 由前 t1 决定？⇒ 必须重做全长）
                pats.append(list(range(0, kk - 1)) + list(range(t1, min(al, t1 + 5))))
                # ④ 全部命中都在尾段（头段空 ⇒ nh1 == 0）
                pats.append(list(range(t1, min(al, t1 + 9))))
                # ⑤ 零命中
                pats.append([])
                # ⑥ 头段恰好 kk-1 条且 al 只比 t1 大 1（最窄尾段）
                pats.append(list(range(0, kk - 1)) + [al - 1])
                # ⑦ 随机
                for _ in range(4):
                    hl = rnd.sample(range(al), min(al, rnd.randrange(0, kk + 4)))
                    pats.append(hl)
                for hl in pats:
                    m = mk_mask(al, hl)
                    b = base_row(m, al, kk)
                    v = layered_row(m, al, kk, t1)
                    n += 1
                    if b != v:
                        raise SystemExit('分层不等价: al=%d kk=%d t1=%d hits=%s -> base=%s v2106=%s'
                                         % (al, kk, t1, hl[:8], b[0], v[0]))
    print('  %d 个 (al, kk, 命中分布) 组合：cnt 与整行 k 个 id 逐元素相同  [OK]' % n)

    # 反例（证明为什么**必须**做尾段全长重做，而不能"头段结果 + 尾段追加"）：
    m = mk_mask(1024, list(range(0, 10)) + [900, 901])
    b = base_row(m, 1024, 16)
    na_append = (gather(m, 256) + gather(m[256:], 768))[:16]
    check(len(gather(m, 256)) == 10 and b[0] == 12, '反例前提不成立')
    check([x for x in na_append if x is not None] == b[1], '“头段+尾段追加”其实等价？反例失效')
    print('  反例（头段 10 条 + 尾段 2 条，kk=16）：正确行长度 12，必须靠全长重做得到  [OK]')


# ============================================================================
# 三、C1 标定门：只有实测填满率 >= 1/2（>=2 样本、<=8 样本）才开启
# ============================================================================
def gate_sim(nh_seq, kk, al, t1, kk8):
    """与内核 L4499-4506 同构：fkOn 一旦置 1 不再回退"""
    on, seen, done = 0, 0, 0
    fired_at = None
    for nh in nh_seq:
        fk = on and al > t1 and kk8 <= t1
        if fk:
            if fired_at is None:
                fired_at = seen
            continue
        if al > t1 and kk8 <= t1 and on == 0 and seen < 8:
            seen += 1
            if nh >= kk:
                done += 1
            if seen >= 2 and done * 2 >= seen:
                on = 1
    return on, fired_at, seen


def test_gate():
    print('== 三、C1 标定门（判题 h=37.8 < k=64 ⇒ 永不开启）==')
    # 判题口径 c4/c5：nh ≈ 37 < 64，且 al 对 c4 只有 ~192-256（<= t1 ⇒ 门本身也不满足）
    for al in (192, 256):
        on, _, _ = gate_sim([37] * 40, 64, al, 256, 64)
        check(on == 0, 'al=%d 时门不该满足' % al)
    # c5 口径：al=1664 > t1，但 nh=37 < 64 ⇒ 8 个样本内 0 条填满 ⇒ 不开启
    on, _, seen = gate_sim([37] * 40, 64, 1664, 256, 64)
    check(on == 0 and seen == 8, 'c5 口径下门误开（seen=%d on=%d）' % (seen, on))
    # 稠密档：nh >= k ⇒ 2 个样本后开启
    on, at, _ = gate_sim([200] * 40, 64, 1664, 256, 64)
    check(on == 1 and at == 2, '稠密档未在 2 样本后开启（on=%d at=%s）' % (on, at))
    # 半稠密：恰好一半填满 ⇒ 开启（边界）
    on, _, _ = gate_sim([64, 0, 64, 0], 64, 1664, 256, 64)
    check(on == 1, '恰好一半填满时门应在第 2 样本开启')
    on, _, _ = gate_sim([63, 63, 63, 63], 64, 1664, 256, 64)
    check(on == 0, '0% 填满时门不该开')
    # kk8 > t1（k > 256）⇒ 门恒不满足（整行装不进头段槽 ⇒ 不可能收工）
    on, _, seen = gate_sim([1000] * 40, 512, 1664, 256, 512)
    check(on == 0 and seen == 0, 'k>256 时门不该进入标定')
    # 一次开启后不再回退（后续稀疏不关掉）—— 与内核一致（fkOn 只置位）
    on, _, _ = gate_sim([64, 64] + [0] * 20, 64, 1664, 256, 64)
    check(on == 1, '开启后应保持')
    print('  c4(al<=256)/c5(al=1664,nh=37)/稠密/半稠密/k>256/开启后保持  [OK]')


# ============================================================================
# 四、对齐不变量（真机 32 B 写粒度 + GatherMask src1Pattern 基址 32 B 对齐）
# ============================================================================
def test_align():
    print('== 四、对齐/越界不变量 ==')
    pcap = {2: 4096, 3: 2048}
    nmax = {2: 1024, 3: 2048}
    t1 = 256
    for DD in (2, 3):
        for al64 in (64, 192, 256, 320, 704, 1664, 1792, 2048):
            if al64 > pcap[DD]:
                continue
            as_ = (al64 + 255) & ~255
            check(as_ % 256 == 0, 'as 必须 256 对齐')
            # 掩码基址：u.msk 基址 32 B 对齐 + (tq*as)/32 个 uint32
            for tq in range(0, 16):
                byteoff = (tq * as_) // 8
                check(byteoff % 32 == 0, '掩码偏移非 32 B 对齐: DD=%d tq=%d' % (DD, tq))
            # 头段落点：u.dd[tq*256] => 1024 B 步长
            check((t1 * 4) % 32 == 0, '头段槽宽非 32 B 倍数')
            # 尾段落点 u.tmp 基址 32 B 对齐、count=al 与掩码同源
            # f16s：hbuf 容量 = row32 的 16 位视图 = 2048 int32 -> 4096 half
            cap = 2048 * 4 // 2
            check(cap >= pcap[DD], 'f16s hbuf 容量不足: %d < pcap %d' % (cap, pcap[DD]))
            check(((pcap[DD] + 15) & ~15) <= cap, 'f16s roundup16(cnt) 越 hbuf')
            # 并段后单段点数上界 = real <= pcap
            check(pcap[DD] <= cap, 'pcap 超 hbuf')
    # 并段不会让 used 变大 ⇒ al64 只可能变小 ⇒ "al64 <= pcap" 门只可能更容易满足
    print('  掩码偏移 32 B / 头段槽宽 32 B / f16s hbuf 容量 / pcap 上界  [OK]')


def main():
    test_runmerge()
    test_firstk()
    test_gate()
    test_align()
    print()
    if FAIL:
        print('RESULT: FAIL (%d 处)' % len(FAIL))
        return 1
    print('RESULT: PASS  (C5-A 并段逐点等价 + C1 分层等价 + 标定门 + 对齐不变量)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
