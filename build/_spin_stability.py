"""在「可接受的拟合解集合」上统计每个 bit 的稳定性 —— 第 130 炮到底证明了什么。

因为 (u, t0) 与整数约束之间存在退化（解集合很大），单发读数**不能**直接给出一张确定的普查表。
本脚本回答一个更弱但可辩护的问题：在「平均相对误差 < 2%」的全部可行解里，
哪些 bit 是**一致**的（= 这一发已经证明的），哪些 bit 在翻（= 必须靠下一发标定炮）。
"""
import sys

BASE = [60.162, 16.757, 4522.060, 135704.802, 105598.611, 3426.017, 80.523, 36.291]
NEW = [5357.091, 83.650, 6261.310, 137020.611, 107699.136, 4641.225, 5679.197, 398.026]
NB = {0: 'carrier', 1: 'k>=64', 2: 'fp16', 3: 'd>=3', 4: '单批∧mk!=2400', 5: 'n>=131072', 6: '单批∧mk==2400'}
TOL = 0.02


def valid(w):
    if w < 1 or w > 159 or w % 2 == 0:
        return False
    return not ((w >> 4 & 1) and (w >> 6 & 1))


def near_valid(x):
    k = int(round(x))
    best = None
    for c in range(max(1, k - 3), min(159, k + 3) + 1):
        if not valid(c):
            continue
        d = abs(x - c)
        if best is None or d < best[0]:
            best = (d, c)
    return best


def main():
    deltas = [n - b for n, b in zip(NEW, BASE)]
    sols = []
    u = 25.0
    while u <= 110.0:
        t0 = 0.0
        while t0 <= 40.0:
            ws, err, ok = [], 0.0, True
            for c, d in enumerate(deltas):
                r = near_valid((d - t0) / u)
                if r is None:
                    ok = False
                    break
                err += abs((d - t0) / u - r[1]) * u / max(abs(d), 1.0)
                ws.append(r[1])
            if ok and err / 8.0 < TOL:
                sols.append((err / 8.0, u, t0, tuple(ws)))
            t0 += 0.5
        u += 0.1
    print('可行解（err < %.0f%%）: %d 个；权重向量 %d 个不同' % (TOL * 100, len(sols), len(set(s[3] for s in sols))))
    if not sols:
        return 1
    print('\n%-6s %-28s %s' % ('用例', '各 bit 一致的取值', '说明'))
    for c in range(8):
        line = []
        stable_bits = []
        for b in range(7):
            vals = set((s[3][c] >> b) & 1 for s in sols)
            if len(vals) == 1:
                v = vals.pop()
                stable_bits.append((b, v))
                line.append('bit%d=%d' % (b, v))
            else:
                line.append('bit%d=?' % b)
        ones = [NB[b] for b, v in stable_bits if v == 1]
        print('%-6d %-28s %s' % (c + 1, ' '.join(line), '命中: ' + (' · '.join(ones) if ones else '（只有载波）')))
    print('\nu 的范围: %.1f – %.1f µs；t0 的范围: %.1f – %.1f µs'
          % (min(s[1] for s in sols), max(s[1] for s in sols),
             min(s[2] for s in sols), max(s[2] for s in sols)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
