"""Exact single-cell targets for the published scoring model, no Judge calls."""
import math
import sys

BEST = (6.660, 4.673, 35.377, 103.879, 88.281, 58.321, 6.713, 5.013)
MIXED = (18.163, 15.440, 92.935, 1572.428, 1024.237, 592.768, 22.053, 19.157)
V464 = (19.121, 16.100, 71.280, 1342.522, 938.955, 452.155, 19.887, 22.201)
LN = math.log(1.5)


def score(t, best):
    return 100 / (1 + math.log(max(1, t / best)) / LN)


def target(t, best, mean_gain):
    if mean_gain == 0:
        return t
    s = score(t, best) + 8 * mean_gain
    return None if s > 100 else best * math.exp(LN * (100 / s - 1))


def audit(label, times):
    if len(times) != 8 or any(not math.isfinite(t) or t <= 0 for t in times):
        raise ValueError("Need eight positive finite times")
    print(label)
    print('cell baseline target(+0.5 mean) cut_us gain(10% faster)')
    for i, (t, b) in enumerate(zip(times, BEST, strict=True), 1):
        v = target(t, b, .5)
        gain = (score(.9 * t, b) - score(t, b)) / 8
        if v is None:
            print(f'c{i} {t:.3f} unreachable -- {gain:+.3f}')
        else:
            assert abs((score(v, b) - score(t, b))/8 - .5) < 1e-11
            print(f'c{i} {t:.3f} {v:.3f} {t-v:.3f} {gain:+.3f}')
    print('halve c4-6', round(sum((score(.5*t,b)-score(t,b))/8
                                for t,b in zip(times[3:6],BEST[3:6])), 3))


if __name__ == "__main__":
    if sys.argv[1:]:
        audit("User data; same frozen BEST", tuple(map(float, sys.argv[1:])))
    else:
        audit("Mixed snapshot; not a full v468 baseline", MIXED)
        audit("v464 first complete submission; illustrative frozen BEST", V464)
