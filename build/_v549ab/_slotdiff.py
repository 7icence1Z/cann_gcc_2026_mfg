# -*- coding: utf-8 -*-
"""OUTBIN vs golden 的**逐槽**定位（lead 第 2 步：错哪些槽、是否成块、`row0/row1` 有没有规律）。

    python -X utf8 -B build/_v549ab/_slotdiff.py <fx> <priv> <i>            # 第 i 发的 OUTBIN
    python -X utf8 -B build/_v549ab/_slotdiff.py <fx> <priv> <i> --bn 40,48

读法（都要报给 lead）：
  ① 错的槽是不是**成块**（同一批相邻 `q`）⇒ 指向"某个核整段没写 / 写错行"；
  ② 错的元素在 `row0` 还是 `row1`（或两行都错）⇒ 区分"扫描漏点"与"落槽错位"；
  ③ 错槽的 `q = slot // K` 落在哪些区间，与候选 `bn`（= 波次 × 物理核数）的分片边界对齐没有：
     `q0 = m*bid/bn`（整除）⇒ 边界 = `q0*K`。若错槽**恰好从某个 `q0*K` 开始到末尾**，那就是"后几个核没跑"。
"""
import importlib.util
import pathlib
import sys

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("ab2", HERE / "ab2.py")
ab2 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab2)
sys.path.insert(0, str(HERE.parents[1] / "build"))
import _devlab  # noqa: E402

R = ab2.REM


def ranges(qs):
    """把升序整数列压成 [(lo,hi,count), ...] 连续段。"""
    out = []
    for q in qs:
        if out and q == out[-1][1] + 1:
            out[-1][1] = q
            out[-1][2] += 1
        else:
            out.append([q, q, 1])
    return out


def main(argv):
    fx, priv, idx = argv[0], argv[1], argv[2]
    bns = [40, 48]
    if "--bn" in argv:
        bns = [int(x) for x in argv[argv.index("--bn") + 1].split(",")]

    meta = (HERE / "fx" / fx / "meta.txt").read_text(encoding="utf-8").split()
    m, K, n, D = int(meta[0]), int(meta[1]), int(meta[2]), int(meta[3])

    local = HERE / "fx" / fx / "_out.bin"
    ab2.sh("ls -l %s/rep_%s_%s/%s.bin" % (R, fx, priv, idx), 60)
    nb = _devlab.get("%s/rep_%s_%s/%s.bin" % (R, fx, priv, idx), str(local))

    got = np.fromfile(local, dtype=np.int64)
    want = np.fromfile(HERE / "fx" / fx / "ref.bin", dtype=np.int64)
    print("== %s priv=%s run=%s  OUTBIN %d B = %d elems | ref %d elems"
          % (fx, priv, idx, nb, got.size, want.size))
    if got.size != want.size:
        print("!! 尺寸不一致 ⇒ 这条 OUTBIN 不可用")
        return 1

    bad = np.nonzero(got != want)[0]
    print("错元素 %d / %d = %.6f  ⇒ precision_ratio = %.7f"
          % (bad.size, want.size, bad.size / want.size, 1.0 - bad.size / want.size))
    if bad.size == 0:
        print("== 无差异 ==")
        return 0

    slot = bad // 2
    row = bad % 2
    bslots = np.unique(slot)
    print("错槽 %d / %d = %.6f  (每槽 2 元素)"
          % (bslots.size, m * K, bslots.size / (m * K)))
    print("其中 row0 错 %d / row1 错 %d / 两行都错 %d"
          % (int(np.sum(np.bincount(row, minlength=2) == 1) and (row == 0).sum()),
             int((row == 1).sum()),
             int(np.sum(np.isin(bslots, slot[row == 0])) - 0)))
    both = np.intersect1d(slot[row == 0], slot[row == 1])
    print("  ⇒ row0 错 %d 处、row1 错 %d 处、两行皆错 %d 槽"
          % (int((row == 0).sum()), int((row == 1).sum()), both.size))

    qs = np.unique(bslots // K)
    print("错槽归属查询数 q = %d / %d" % (qs.size, m))
    seg = ranges(qs.tolist())
    print("按 q 压成 %d 个连续段；最大 5 段：" % len(seg))
    for lo, hi, c in sorted(seg, key=lambda t: -t[2])[:5]:
        print("   q ∈ [%d, %d] 共 %d 个查询 ⇒ 槽 [%d, %d]" % (lo, hi, c, lo * K, (hi + 1) * K - 1))

    for bn in bns:
        bounds = sorted({(m * b) // bn for b in range(bn + 1)})
        hit = sum(1 for q in qs.tolist() if q in bounds)
        print("候选 bn=%-3d 分片边界 %d 个：错查询落在边界上的 %d 个" % (bn, len(bounds), hit))
        # 每个核负责的 q 区间里错多少
        worst = []
        for b in range(bn):
            lo, hi = bounds[b] if b < len(bounds) else m, bounds[min(b + 1, len(bounds) - 1)]
            lo = (m * b) // bn
            hi = (m * (b + 1)) // bn
            if hi <= lo:
                continue
            c = int(np.sum((qs >= lo) & (qs < hi)))
            if c:
                worst.append((b, lo, hi, c))
        print("  核内错查询：%d/%d 个核非零；最大的 5 个核 %s"
              % (len(worst), bn, sorted(worst, key=lambda t: -t[3])[:5]))

    v = np.unique(np.stack([got[bad], want[bad]], 1), axis=0)
    print("(got, want) 取值组合数 %d，前 8 个：" % v.shape[0])
    for g, w in v[:8]:
        print("   got=%-7d want=%-7d ×%d" % (g, w, int(np.sum((got[bad] == g) & (want[bad] == w)))))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
