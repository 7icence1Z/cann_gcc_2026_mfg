# -*- coding: utf-8 -*-
"""满填档夹具生成器（新文件，不改任何既有脚本）。

两条口径教训（2026-11-23 本地实测）：
 ① **不许用「最小 |d2-r2| 裕度」当门槛**：950x16384 个距离里离阈值最近的一定 <1e-6，
    gen_fx2.py 的 1e-5/3e-5 只在小 n 上成立。
 ② **也不许用「min(hits) >= K+2」当门槛**：fp16 坐标只有 ~2^11 个格点 ⇒ 命中数分布远宽于二项
    （实测 mean 92.8 时 min 低到 27，= 6.7σ）⇒ 那个门槛永远过不了。
 正确判据 = **顶满率 >= 99.5%**：少数稀疏查询不影响"满填档"这个性质，且空槽开销按实测份额扣掉。

用法:
  python -B build\gridcut\gen_full.py <outdir> <m> <K> <n> <D> <dtype> [target_hits] [seed]
  target_hits 默认 = K（顶满档）；给 32 就是 50% 填的对照档。
"""
import pathlib
import sys

import numpy as np


def try_seed(seed, m, K, n, D, dt, target, slack):
    r = (float(np.sqrt(slack * target / (np.pi * n))) if D == 2 else
         float(np.cbrt(3.0 * slack * target / (4.0 * np.pi * n))) if D == 3 else
         float((slack * target / (n * 2.0 ** D)) ** (1.0 / D)))
    r2 = float(np.float32(r * r))
    rng = np.random.default_rng(seed)
    x = rng.random((n, D)).astype(dt)
    y = rng.random((m, D)).astype(dt)
    xd, yd = x.astype(np.float64), y.astype(np.float64)
    ref = np.full((2, m * K), -1, np.int64)
    hits = np.empty(m, np.int64)
    for i in range(m):
        d = xd - yd[i]
        a32 = (d * d).sum(axis=1).astype(np.float32).astype(np.float64)
        h = np.nonzero(a32 <= r2)[0]
        hits[i] = min(h.size, K)
        ref[0, i * K:i * K + hits[i]] = i
        ref[1, i * K:i * K + hits[i]] = h[:K]
    return r, x, y, ref, hits


def main(a):
    out = pathlib.Path(a[0])
    m, K, n, D = int(a[1]), int(a[2]), int(a[3]), int(a[4])
    dt = np.float16 if (len(a) > 5 and a[5] == "fp16") else np.float32
    target = int(a[6]) if len(a) > 6 else K
    seed = int(a[7]) if len(a) > 7 else 20261123
    # 目标顶满率：target==K 时要求 99.5% 查询顶满；否则只要求平均填充达到 target/K
    need = int(np.ceil(0.995 * m)) if target >= K else 0

    for slack in (0.85, 1.0, 1.2, 1.45, 1.7, 2.0, 2.4, 2.8, 3.3, 3.9):
        for bump in range(3):
            r, x, y, ref, hits = try_seed(seed + bump, m, K, n, D, dt, target, slack)
            nfull = int((hits >= K).sum())
            ok = (nfull >= need) if need else (abs(float(hits.mean()) - target) <= 0.12 * target)
            if ok:
                px = np.array([0, n], np.int64)
                py = np.array([0, m], np.int64)
                out.mkdir(parents=True, exist_ok=True)
                x.tofile(str(out / "x.bin"))
                y.tofile(str(out / "y.bin"))
                px.tofile(str(out / "ptrx.bin"))
                py.tofile(str(out / "ptry.bin"))
                ref.tofile(str(out / "ref.bin"))
                (out / "meta.txt").write_text(
                    "%d %d %d %d 1 1 %.6f %s\n"
                    % (m, K, n, D, r, "fp16" if dt is np.float16 else "fp32"),
                    encoding="utf-8")
                emp = int((K - hits).sum())
                print("FULLFIX %s m=%d K=%d n=%d D=%d %s r=%.6f slack=%.2f seed=%d "
                      "顶满=%d/%d 零命中=%d 空槽=%d 空槽占比=%.2f%% minHits=%d meanHits=%.1f"
                      % (out.name, m, K, n, D, dt.__name__, r, slack, seed + bump,
                         nfull, m, int((hits == 0).sum()), emp, 100.0 * emp / (m * K),
                         int(hits.min()), float(hits.mean())))
                return
    raise SystemExit("slack 扫到 3.9 仍未达标")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(sys.argv[1:])