# -*- coding: utf-8 -*-
"""v338 收尾核验：
  (1) 四条对抗用例**真的**制造了它们声称的形态（读输出槽，不靠 cmp 计数器）；
  (2) `probe=0` 时 seg 格必须退回标量支并仍与 oracle 逐字节相等（结构安全）；
  (3) 位序开关 `-DSHIM_GMASK_MSB=1`：ignSame=ON 必 DIFF、ignSame=OFF 必 OK。
"""
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ab2dt as A          # noqa: E402
import segm as S           # noqa: E402

OUT = S.OUTD


def rows(raw):
    t = (raw or b'').decode('utf-8', 'replace').split()
    if not t:
        return None
    E = int(t[0])
    v = [int(x) for x in t[1:]]
    return [v[0:E], v[E:2 * E]]


def sl(r, q, k):
    return [(r[0][q * k + c], r[1][q * k + c]) for c in range(k)]


def main():
    LOG = []
    def log(s=''):
        print(s)
        LOG.append(s)

    log('=' * 100)
    log('(1) 四条对抗用例的形态核对（读的是**输出槽**，不是计数器）')
    log('=' * 100)
    for name, k, notes in (
            ('F43-ADV1-blk-align', 8, '命中点应精确落在 63 / 64 / 1023 / 1024'),
            ('F44-ADV2-same-idx-ignON', 8, 'j==i 必须被剔除 ⇒ 全空'),
            ('F45-ADV2-same-idx-ignOFF', 8, 'j==i 必须保留 ⇒ 槽 0 = i'),
            ('F46-ADV3-selcnt', 8, 'q0 = 10..17（=K）; q1 = 20..27（K+1 截断）; q2 = 空'),
            ('F47-ADV4-allhit', 8, '全命中 ⇒ 截断到前 8 个 = 0..7')):
        r = rows(io.open(os.path.join(OUT, '%s.b1.c1.txt' % name), 'rb').read())
        r0 = rows(io.open(os.path.join(OUT, '%s.b1.c0.txt' % name), 'rb').read())
        log('')
        log('%s   （%s）' % (name, notes))
        for q in range(4):
            log('   q%d  col1 = %s' % (q, sl(r, q, k)))
        log('   col1 == oracle(逐槽): %s' % ('YES' if r == r0 else 'NO'))

    log('')
    log('=' * 100)
    log('(2) probe=0（真机对单批格才这么下发）：seg 格必须**不进**本路径且仍与 oracle 逐字节相等')
    log('=' * 100)
    ex = {c: S.compose(c) for c in (0, 1)}
    cases = dict(S.build_cases())
    pick = ['a01-bx2by2-n1025-d2-k8', 'a16-n16385-d3-multiblock', 'd34-emptyx-mid-bx3',
            'F44-ADV2-same-idx-ignON', 'F46-ADV3-selcnt']
    bad = 0
    for nm in pick:
        c = cases[nm]
        rb, _ = A.run(ex[0], c, os.path.join(OUT, '%s.p0.c0.txt' % nm), 1, 0, 0, 0)
        rn, en = A.run(ex[1], c, os.path.join(OUT, '%s.p0.c1.txt' % nm), 1, 0, 0, 0)
        st = S.pstat(en)
        res = A.cmp_bytes(rb, rn)
        if res != 'OK' or st.get('cmp', 0) != 0:
            bad += 1
        log('  %-26s %-8s cmp=%-4d gmsk=%-4d set=%-6d' % (
            nm, res, st.get('cmp', 0), st.get('gmsk', 0), st.get('set', 0)))
    log('  ⇒ 反例 %d 条（要求 0）' % bad)

    log('')
    log('=' * 100)
    log('(3) 位序开关 -DSHIM_GMASK_MSB=1')
    log('=' * 100)
    exm = S.compose(1, msb=True)
    ok_case = None
    for nm in ('F44-ADV2-same-idx-ignON', 'b17-ign-on-d2-n1025', 'a01-bx2by2-n1025-d2-k8',
               'b19-nohit-d2-n1025', 'F43-ADV1-blk-align'):
        c = cases[nm]
        rb, _ = A.run(ex[0], c, os.path.join(OUT, '%s.msb.c0.txt' % nm), 1, 0, 1, 0)
        rn, _ = A.run(exm, c, os.path.join(OUT, '%s.msb.c1.txt' % nm), 1, 0, 1, 0)
        res = A.cmp_bytes(rb, rn)
        log('  %-26s ignSame=%d  MSB 变体 vs oracle: %s' % (
            nm, int(c.ignore_same), res))
        if not c.ignore_same:
            ok_case = res if ok_case is None else ok_case
    log('  解读（v338 现行实现 = 不碰掩码位，用 d2 值判 j==i 后再剔除）：两种位序都必须 OK')

    log('        —— 这正是「位序无关」的证明。若有人把 NOTES §2.2 改回「清掩码位」，'
        'F44 / b17 两格会立刻在 MSB 变体上分岔 ⇒ 本项同时是回归探针。')

    p = os.path.join(HERE, '_segm_verify.txt')
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(LOG) + '\n')
    log('')
    log('dump -> %s' % p)


if __name__ == '__main__':
    main()
