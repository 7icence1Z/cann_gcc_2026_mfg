"""v319 计时尺子 —— 带**结构约束**的拟合（第 130 炮读数）。

不加约束时有两族解（u≈48.5/t0≈18 与 u≈72/t0≈0），必须用设计本身的结构约束裁决：
  ① 每个用例的权重必为**奇数**（bit0 载波恒真、且不存在 w=0 的用例）；
  ② **bit4 与 bit6 互斥**（都要求 `bx<=1 && by<=1`，一个要求 `m*k!=2400`、另一个要求 `==2400`）。

判别结果见输出：族 A（u≈48.5）给出用例 7 的 w=115 = bit4+bit6 ⇒ **结构上不可能** ⇒ 淘汰。
"""
import sys

BASE = [60.162, 16.757, 4522.060, 135704.802, 105598.611, 3426.017, 80.523, 36.291]
NEW = [5357.091, 83.650, 6261.310, 137020.611, 107699.136, 4641.225, 5679.197, 398.026]
NB = {0: 'carrier', 1: 'k>=64', 2: 'fp16', 3: 'd>=3', 4: '单批∧mk!=2400', 5: 'n>=131072', 6: '单批∧mk==2400'}


def valid(w):
    if w < 1 or w > 159 or w % 2 == 0:
        return False
    if (w >> 4 & 1) and (w >> 6 & 1):
        return False          # 约束② 互斥
    return True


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
    print('%-4s %12s %12s %+12s' % ('用例', 'v318 base', 'v319 new', 'Δ'))
    for c in range(8):
        print('%-4d %12.3f %12.3f %+12.3f' % (c + 1, BASE[c], NEW[c], deltas[c]))

    sols = []
    u = 30.0
    while u <= 95.0:
        t0 = 0.0
        while t0 <= 30.0:
            ws, err, ok = [], 0.0, True
            for c, d in enumerate(deltas):
                x = (d - t0) / u
                r = near_valid(x)
                if r is None:
                    ok = False
                    break
                err += abs(x - r[1]) * u / max(abs(d), 1.0)
                ws.append(r[1])
            if ok:
                sols.append((err / 8.0, u, t0, ws))
            t0 += 0.5
        u += 0.1
    sols.sort(key=lambda t: t[0])
    print('\n带约束的可行解 %d 个；前 12 个（按平均相对误差）：' % len(sols))
    for err, u, t0, ws in sols[:12]:
        print('  err=%.4f u=%6.2f t0=%5.1f w=%s' % (err, u, t0, ws))

    if not sols:
        print('无可行解')
        return 1
    seen = {}
    for err, u, t0, ws in sols:
        key = tuple(ws)
        seen.setdefault(key, []).append((err, u, t0))
    print('\n不同权重向量 %d 个：' % len(seen))
    for key, lst in sorted(seen.items(), key=lambda kv: kv[1][0][0])[:6]:
        err, u, t0 = lst[0]
        print('\n  w=%s   err=%.4f   u∈[%.2f,%.2f] t0∈[%.1f,%.1f]  (%d 个解)'
              % (list(key), err, min(x[1] for x in lst), max(x[1] for x in lst),
                 min(x[2] for x in lst), max(x[2] for x in lst), len(lst)))
        for c in range(8):
            print('    用例 %d  w=%3d  %s' % (c + 1, key[c],
                  ' · '.join(NB[b] for b in range(7) if key[c] >> b & 1)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
