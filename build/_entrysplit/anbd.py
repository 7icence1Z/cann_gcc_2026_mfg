"""blockDim 尾效应探针分析（v564-bdprobe）。

读 `build/_entrysplit/bd/p{1,2}_<dim>.txt`（每次 `run4.sh runb v564 c1n1024,gt_4096 20 3 60`
一份，p1 = 正向 48→19，p2 = 反向 19→48），按 `(dim, fixture)` 汇总：
  - `T_EVT` 的 med（3 轮 × 2 趟 = 6 个样本，取中位）—— **裁决口径**
  - `T_EVT` 的 min（6 个里最小的）—— 抗噪参考
  - `T_ENQ` 的 drain / enq —— 用来**证明旋钮真的动了**（核数变化必然改 drain）
另外打印每档的**波数** `W = ceil(m/dim)` 与利用率 `m/(dim*W)`（m=75），
因为尾效应的机制只能是「波数」或「每核条数」，两者都由 `ceil` 决定。

用法：python -X utf8 -B build/_entrysplit/anbd.py
"""
import pathlib
import re
import statistics

HERE = pathlib.Path(__file__).resolve().parent
BD = HERE / "bd"
M = 75
DIMS = [48, 38, 25, 19]


def read(path):
    d = path.read_bytes()
    if d[:2] == b"\xff\xfe":
        return d.decode("utf-16")
    return d.decode("utf-8", "replace")


def main():
    samples = {}   # (dim, fx) -> {"med": [...], "min": [...], "drain": [...], "enq": [...]}
    for passno in (1, 2):
        for dim in DIMS:
            p = BD / ("p%d_%d.txt" % (passno, dim))
            if not p.exists():
                print("!! 缺文件 %s" % p.name)
                continue
            txt = read(p)
            for ln in txt.splitlines():
                ln = ln.strip()
                m = re.match(r"^T_EVT\s+(\S+)\s+med=([\d.]+)\s+min=([\d.]+)", ln)
                if m:
                    k = (dim, m.group(1))
                    s = samples.setdefault(k, {"med": [], "min": [], "drain": [], "enq": []})
                    s["med"].append(float(m.group(2)))
                    s["min"].append(float(m.group(3)))
                    continue
                m = re.match(r"^T_ENQ\s+(\S+)\s+enq_us=([\d.]+)\s+drain_us=([\d.]+)", ln)
                if m:
                    k = (dim, m.group(1))
                    s = samples.setdefault(k, {"med": [], "min": [], "drain": [], "enq": []})
                    s["enq"].append(float(m.group(2)))
                    s["drain"].append(float(m.group(3)))

    fxs = sorted({fx for (_, fx) in samples})
    print("== 逐档（T_EVT 的 6 个样本取中位；min 取 6 个里最小；drain/enq 取中位）==")
    for fx in fxs:
        print("\n-- %s（m=75）--" % fx)
        print("  dim   波数W 利用%  EVT_med  EVT_min   drain    enq   Δ(med, 对48)  Δ(min, 对48)")
        base_med = None
        base_min = None
        for dim in DIMS:
            s = samples.get((dim, fx))
            if not s or not s["med"]:
                continue
            med = statistics.median(s["med"])
            mn = min(s["min"])
            dr = statistics.median(s["drain"]) if s["drain"] else float("nan")
            eq = statistics.median(s["enq"]) if s["enq"] else float("nan")
            w = -(-M // dim)
            util = 100.0 * M / (dim * w)
            if base_med is None:
                base_med, base_min = med, mn
            print("  %-4d  %-5d %5.1f  %8.3f %8.3f  %7.3f %6.3f  %+12.3f %+14.3f"
                  % (dim, w, util, med, mn, dr, eq, med - base_med, mn - base_min))

    print("\n== 配对差分（同一趟内 48 档 vs 其它档，抵消会话漂移）==")
    for fx in fxs:
        print("-- %s --" % fx)
        for dim in DIMS[1:]:
            ds = []
            for passno in (1, 2):
                a = samples.get((48, fx), {}).get("med", [])
                b = samples.get((dim, fx), {}).get("med", [])
                # 每趟各 3 轮，一一相减
                if len(a) == 6 and len(b) == 6:
                    off = 0 if passno == 1 else 3
                    ds += [b[off + i] - a[off + i] for i in range(3)]
            if ds:
                print("   %2d 核 − 48 核：med %+7.3f µs（配对 %d 对，逐对范围 %+.3f ~ %+.3f）"
                      % (dim, statistics.median(ds), len(ds), min(ds), max(ds)))

    print("\n== 判据（lead 预先写死）==")
    print("  某档比 48 低 ≥2 µs ⇒ 上报、做成一行包；≤1 µs ⇒ 与入口线同命运、收档")
    print("  机制提示：波数 W = ceil(75/dim)；dim ∈ [25,75] 恒为 2 波，dim=19 ⇒ 4 波")


if __name__ == "__main__":
    main()
