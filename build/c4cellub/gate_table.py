"""把 34 用例门禁的 CASES 表逐条喂进门算术，预测新臂会接管哪几条（纯算术，不编译）。"""
import os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
import run_suite as RS                                     # noqa: E402

BIG = 3.0e38


def takes(n, m, d, k, r, dt, bx, by, bn):
    """与 RadiusCellUB2D 的门一一对应（见 op_kernel/radius.cpp 门段）。"""
    seg = (bx > 1) or (by > 1)
    why = []
    if d != 2:
        why.append('D!=2')
    if str(dt).lower().endswith('16'):
        why.append('fp16')
    if seg:
        why.append('seg')
    if not (1 <= bn <= 64):
        why.append('bn')
    if not (1 <= m <= 32768):
        why.append('m')
    if m < bn:
        why.append('m<bn')
    if not (32 <= k <= 256 and k % 8 == 0):
        why.append('k')
    if not (256 <= n <= 262144):
        why.append('n')
    if not (r > 0 and r * r <= BIG):
        why.append('r')
    return (not why), ' '.join(why)


def main():
    tot = 0
    hit1 = hit40 = 0
    print('%-24s %6s %7s %3s %3s %4s %-4s %-6s %s' % ('case', 'n', 'm', 'd', 'k', 'bn', 'dt', 'seg', 'arm'))
    for c in RS.CASES:
        name, n, m, d, k, r, dt, ign, same, half, bx, by, bns = c
        bn1, why1 = takes(n, m, d, k, r, dt, bx, by, 1)
        seg = (bx > 1) or (by > 1)
        preds = []
        for bn in bns:
            ok, why = takes(n, m, d, k, r, dt, bx, by, bn)
            preds.append('%s@%d%s' % ('TAKE' if ok else 'decl', bn, '' if ok else '(' + why + ')'))
            tot += 1
            if ok:
                if bn == 1:
                    hit1 += 1
                if bn == 40:
                    hit40 += 1
        print('%-24s %6d %7d %3d %3d %3s %-4s %-6s %s' % (
            name[:24], n, m, d, k, str(bns), dt, 'seg' if seg else '-', ' '.join(preds)))
    print('-' * 100)
    print('档位行数 %d；新臂接管 bn=1 档 %d 行、bn=40 档 %d 行' % (tot, hit1, hit40))


if __name__ == '__main__':
    main()
