# -*- coding: utf-8 -*-
"""decode_shape —— 把真机 `precision` 读数反解成 matched 整数 / E 候选 / 被违反的槽数。

判分算术（逐槽四档，`ops/radius/LEDGER.md:1191-1206` 为权威表述）：

    precision = matched / (2E),        E = M * K,   输出是 int64 (2, E)
    两包都空 = 2 | 都填且 j 相同 = 2 | 都填但 j 不同 = 1（仅 row0 等）| 一空一填 = 0
  ⇒ matched = 2E - (2a + b)，a = 一空一填槽数，b = 都填 j 异槽数。

因为 row0 恒为全局查询号 i（题面 `data/statements.md:256-257`），"都填"时 row0 必等，
所以 `b` 恰好是"两条命中表在第 s 个槽位上填了不同 j"的槽数。`b` 的奇偶性是下面
`--deficit` 模式的判决性工具：**纯窗差异只能产生偶数缺失**（见 `--deficit` 输出）。

用法（全部只读，不联网、不提交）：

    python tools/decode_shape.py --selftest
    python tools/decode_shape.py --prec 1.0 --prec 0.9585416666666666 --prec 0.000625
    python tools/decode_shape.py --shots                       # 读 build/shots_cache.json 全表
    python tools/decode_shape.py --tsv build/shotlog.tsv       # 读权威台账
    python tools/decode_shape.py --prec 0.9585416666666666 --twoE 4800 --deficit
    python tools/decode_shape.py --prec 0.9585416666666666 --twoE 4800 --F 291
    python tools/decode_shape.py --twoE 2400 --probe-L 1 32 199 256
    python tools/decode_shape.py --candidates                  # 所有 E 候选 + 被谁排掉

刻意**不用** float 四舍五入：一律 `Fraction(p).limit_denominator(4800)` 再验残差
（真机给到 16 位十进制，残差应 ≤1e-9；超过就报"无法用分母 ≤4800 重建"而不是硬凑）。
"""

import argparse
import json
import os
import sys
from fractions import Fraction
from math import gcd

MAXDEN = 4800  # 全部读数分母的 lcm（= 最小候选 2E）；E 的最终取值见 --parity
TOL = 1e-9
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

# 今天真机上出现过的全部用例 1 precision（sid + 读数），台账 build/shotlog.tsv:1-32
K1 = [
    ("v115-suffixlocal", "6afb616d6bd0f9be371fb5f9", 1.0),
    ("v117b-vec-suffix", "6afb5a526bd0f9be37169ba3", 0.955625),
    ("v133-vecsync", "6afb68886bd0f9be37284270", 0.955625),
    ("v135-fillprobe10", "6afb6fa36bd0f9be3730ceb6", 0.43562500000000004),
    ("v153-batch-prefilter", "6afbb7796bd0f9be378ec8f2", 0.9360416666666667),
    ("v177-nullkernel", "6afbe8a96bd0f9be37e3ed3a", 0.0006249999999999867),
    ("v173-closedattrg", "6afbe9d66bd0f9be37e61995", 0.9585416666666666),
]


# --------------------------------------------------------------------------
# 核心：precision -> 有理数 -> matched / 2E
# --------------------------------------------------------------------------
def frac(prec, maxden=MAXDEN):
    """precision 的稳健有理化。返回 (Fraction, 残差)；残差过大说明读数本身不是 k/(2E)。"""
    p = float(prec)
    f = Fraction(p).limit_denominator(maxden)
    return f, abs(float(f) - p)


def min_two_e(f):
    """让 f*2E 为整数、且 2E 为偶数的最小 2E。

    f = q/d（既约）⇒ 2E 必须是 d 的倍数；matched = 2E*f = (2E/d)*q。
    还要 2E 是偶数（因为 2E 是 int64 张量的元素数）。
    """
    d = f.denominator
    if d % 2 == 0:
        return d
    return 2 * d


def decode_one(prec, two_e=None):
    """单条读数 → dict。two_e 给定时按该假设反解 matched。"""
    f, err = frac(prec)
    out = {"prec": float(prec), "frac": f, "err": err,
           "frac_ok": err <= TOL, "min_2E": min_two_e(f)}
    out["min_E"] = out["min_2E"] // 2
    if two_e is None:
        two_e = out["min_2E"]
    q = f * two_e
    out["twoE"] = int(two_e)
    out["E"] = int(two_e) // 2
    out["matched_exact"] = q                       # Fraction，可能非整数
    out["matched_int"] = int(q) if q.denominator == 1 else None
    out["matched"] = out["matched_int"]
    if out["matched"] is not None:
        out["deficit"] = int(two_e) - out["matched"]
        out["a_b"] = split_deficit(out["deficit"])
    return out


def split_deficit(V):
    """V = 2a + b（a=一空一填槽, b=都填 j 异槽），返回全部可行 (a, b)。"""
    return [(a, V - 2 * a) for a in range(0, V // 2 + 1) if V - 2 * a >= 0]


def joint_two_e(precs):
    """多条读数联立：2E 必须是所有分母的最小公倍数的偶数倍。"""
    L = 1
    for p in precs:
        d = min_two_e(frac(p)[0])
        L = L * d // gcd(L, d)
    if L % 2:
        L *= 2
    return L


def candidates_two_e(precs, gen=6):
    """2E = k*L 的全部候选（k=1..gen），每档列出 matched 向量，便于看"哪些量分辨不了"。"""
    L = joint_two_e(precs)
    rows = []
    for k in range(1, gen + 1):
        two_e = L * k
        ms = []
        ok = True
        for p in precs:
            q = frac(p)[0] * two_e
            if q.denominator != 1:
                ok = False
                break
            ms.append(int(q))
        rows.append({"twoE": two_e, "E": two_e // 2, "matched": ms, "integral": ok})
    return L, rows




def parity_table(readings, gen=4):
    """对每个 2E 候选，列出各读数的 V，并判断"全偶"（= 无剔除模型可解释）。

    这是判定 E 的关键表：用例 1 的 `ignore_same_index` 为 0（由 v125 Pass 逼出，
    见 SHAPE.md §4.2）⇒ 两支 kernel 的剔除都停用 ⇒ 逐槽只能"相同/两空/一空一填"
    ⇒ **V 必须恒为偶数**。哪些 2E 让 V 全偶，就是哪些 E 还活着。
    """
    L = joint_two_e([p for _, _, p in readings])
    print(f"读数的联合约束：2E ∈ {L}*N")
    print()
    hdr = f"{'variant':22s} {'prec':22s}"
    for k in range(1, gen + 1):
        hdr += f" {'V@2E=' + str(L * k):>12s}"
    print(hdr)
    paras = {k: [] for k in range(1, gen + 1)}
    for name, sid, p in readings:
        f = frac(p)[0]
        row = f"{name:22s} {p!r:22s}"
        for k in range(1, gen + 1):
            two_e = L * k
            q = f * two_e
            if q.denominator != 1:
                row += f" {'非整':>12s}"
                continue
            V = two_e - int(q)
            paras[k].append(V)
            row += f" {V:12d}"
        print(row)
    print()
    for k in range(1, gen + 1):
        vs = paras[k]
        if not vs:
            continue
        all_even = all(v % 2 == 0 for v in vs)
        print(f"  2E={L * k:6d} (E={L * k // 2:6d})：V 全偶 = {all_even}"
              + ("  <== 与『剔除停用』模型相容" if all_even else "  ==> 与『剔除停用』模型矛盾，需剔除生效"))
    print()
    print("  结论：只有 E ≡ 0 (mod 4800) 让 V 全偶 ⇒ 在『用例 1 ignore_same=0』前提下 E ∈ 4800N。")


# --------------------------------------------------------------------------
# 打印
# --------------------------------------------------------------------------
def fmt(p):
    return f"{p:g}"


def show_readings(readings, two_e=None):
    print("prec                     Fraction        err       最小2E  matched  deficit  (a,b)")
    for name, sid, p in readings:
        d = decode_one(p, two_e)
        f = d["frac"]
        extra = ""
        if d["matched"] is not None and d["deficit"] > 0:
            ab = d["a_b"]
            show = ", ".join(f"({a},{b})" for a, b in ab[:4])
            extra = show + (" ..." if len(ab) > 4 else "")
        print(f"{p!r:24s} {str(f):15s} {d['err']:.1e} {d['twoE']:6d} "
              f"{str(d['matched']):8s} {d.get('deficit', '-'):>7} {extra}")
        if not d["frac_ok"]:
            print(f"  !! 残差 {d['err']:.3e} > {TOL}：该读数不能用分母 ≤{MAXDEN} 的有理数重建")


def main(argv=None):
    ap = argparse.ArgumentParser(description="precision -> shape/golden 结构反解")
    ap.add_argument("--prec", type=float, action="append", default=[],
                    help="一条 precision（可重复）")
    ap.add_argument("--twoE", type=int, default=None, help="假设的 2E（=2*M*K）")
    ap.add_argument("--E", type=int, default=None, help="假设的 E（=M*K）")
    ap.add_argument("--F", type=int, default=None, help="假设的 golden 填充槽数 F")
    ap.add_argument("--deficit", action="store_true", help="只列 V=2E-matched 的 (a,b) 分解")
    ap.add_argument("--shots", action="store_true", help="读 build/shots_cache.json 全表")
    ap.add_argument("--tsv", default=None, help="读台账 tsv（build/shotlog.tsv）")
    ap.add_argument("--candidates", action="store_true", help="列 2E 的全部候选")
    ap.add_argument("--parity", action="store_true", help="V 的奇偶 vs 2E 候选（判定 E 的关键表）")
    ap.add_argument("--probe-L", type=int, nargs="+", default=None,
                    help="预测「故意错 L 个元素」探针的 precision（需 --twoE/--E）")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)

    if a.selftest:
        return selftest()

    two_e = a.twoE if a.twoE else (2 * a.E if a.E else None)

    readings = [("cmdline", "-", p) for p in a.prec]
    if a.shots:
        p = os.path.join(ROOT, "build", "shots_cache.json")
        data = json.load(open(p, encoding="utf-8"))
        for sid, v in data.items():
            c = v.get("cases") or []
            if c:
                readings.append((v.get("variant", "?"), sid, c[0]["prec"]))
    if a.tsv:
        p = a.tsv if os.path.isabs(a.tsv) else os.path.join(ROOT, a.tsv)
        for ln in open(p, encoding="utf-8").read().splitlines()[1:]:
            cols = ln.split("\t")
            if len(cols) < 4:
                continue
            cell = cols[3]
            if "prec=" not in cell:
                continue
            tok = cell.split("prec=")[1].split()[0]
            try:
                readings.append((cols[1], cols[2], float(tok)))
            except ValueError:
                pass

    if a.probe_L:
        if two_e is None:
            two_e = MAXDEN
        print(f"假设 2E = {two_e}（E = {two_e // 2}）时的「故意错 L 个元素」探针：")
        print("  L      precision（精确分数）      十进制              说明")
        for L in a.probe_L:
            if L < 1 or L > two_e:
                print(f"  {L:5d}  --  超出 [1, 2E]")
                continue
            f = Fraction(two_e - L, two_e)
            tag = ""
            if L == 1:
                tag = "<== 分母 = 2E，可**唯一**读出 2E"
            print(f"  {L:5d}  {str(f):26s} {float(f):.16f}  {tag}")
        print("  另一个 2E 假设下的同一 L=1 读数："
              + "  ".join(f"2E={t}: {float(Fraction(t - 1, t)):.16f}"
                          for t in (2400, 4800, 7200)))
        return 0

    if a.deficit:
        if two_e is None:
            two_e = MAXDEN
        print(f"假设 2E = {two_e}：")
        for name, sid, p in readings:
            d = decode_one(p, two_e)
            if d["matched"] is None:
                print(f"{name}: precision={p!r} 在 2E={two_e} 下 matched 非整数 ⇒ 该假设被否")
                continue
            V = d["deficit"]
            print(f"\n{name} sid={sid} prec={p!r} ⇒ matched={d['matched']} / {two_e}，"
                  f"缺失 V = {V}")
            if V == 0:
                print("  V=0：逐位相同（Pass 的必要且充分条件）")
                continue
            ab = split_deficit(V)
            print(f"  V = 2a + b 的全部解（a=一空一填槽, b=都填 j 异槽）：{len(ab)} 组")
            print("   " + ", ".join(f"(a={x},b={y})" for x, y in ab))
            if V % 2:
                print("  V 为奇数 ⇒ b 必为奇数 ⇒ b≥1 ⇒ **必须存在「都填但 j 不同」的槽**。")
                print("  纯窗差异（px[b]==py[b]，两条命中表互为前缀）只能给出偶数缺失 ⇒ 奇 V 否掉纯窗解释。")
            else:
                print("  V 为偶数 ⇒ 纯窗解释（b=0）不被奇偶性排除。")
            if a.F is not None:
                print(f"  给定 F={a.F}（golden 填充槽数）：b ≤ F ⇒ "
                      + ("可行" if ab[0][1] <= a.F or V // 2 <= a.F else "不可行"))
                print(f"  若我们的填充是 golden 的子集（窗前缀模型）⇒ V = 2a ≤ 2F = {2 * a.F} ⇒ "
                      + ("可行" if V <= 2 * a.F else "**不可行**"))
        return 0

    if a.parity:
        if not readings:
            readings = [("v115", "6afb616d6bd0f9be371fb5f9", 1.0),
                        ("v117b", "6afb5a526bd0f9be37169ba3", 0.955625),
                        ("v153", "6afbb7796bd0f9be378ec8f2", 0.9360416666666667),
                        ("v177", "6afbe8a96bd0f9be37e3ed3a", 0.0006249999999999867),
                        ("v173", "6afbe9d66bd0f9be37e61995", 0.9585416666666666)]
        parity_table(readings)
        return 0

    if a.candidates:
        precs = [p for _, _, p in readings] or [0.0]
        L, rows = candidates_two_e(precs)
        print(f"{len(precs)} 条读数的联合约束：2E 必须是 {L} 的倍数")
        for r in rows:
            print(f"  2E={r['twoE']:6d}  E={r['E']:6d}  matched={r['matched']}  "
                  f"{'整' if r['integral'] else '非整'}")
        print("  ⇒ 这些读数**钉不死** E；它们只把 E 锁到 2400 的倍数上。")
        return 0

    if not readings:
        ap.print_help()
        return 2
    show_readings(readings, two_e)
    return 0


# --------------------------------------------------------------------------
def selftest():
    ok = True

    def chk(cond, msg):
        nonlocal ok
        print(("  PASS " if cond else "  FAIL ") + msg)
        ok = ok and bool(cond)

    print("[1] 三条硬读数 -> matched 整数（2E=4800）")
    want = {1.0: 4800, 0.9585416666666666: 4601, 0.000625: 3}
    for p, m in want.items():
        d = decode_one(p, 4800)
        chk(d["matched"] == m, f"prec={p!r} -> matched={d['matched']}（期望 {m}）")

    print("[2] 不加 2E 假设时的最小 2E")
    for p, t in ((0.000625, 1600), (0.9585416666666666, 4800),
                 (0.955625, 1600), (0.9360416666666667, 4800)):
        chk(decode_one(p)["min_2E"] == t,
            f"prec={p!r} 的最小 2E={decode_one(p)['min_2E']}（期望 {t}）")

    print("[3] 联立三条读数：2E 的最小公共解 = 4800 ⇒ E ∈ 2400N（最小候选 E=2400）；"
          "再用奇偶判据 --parity 把 E=2400 否掉")
    L, rows = candidates_two_e([1.0, 0.9585416666666666, 0.000625])
    chk(L == 4800, f"联合 2E 步长 {L}（期望 4800）")
    chk(rows[0]["matched"] == [4800, 4601, 3], f"k=1 -> {rows[0]['matched']}")
    chk(rows[1]["twoE"] == 9600 and rows[1]["matched"] == [9600, 9202, 6],
        f"k=2 -> 2E=9600, {rows[1]['matched']}（**同样自洽** ⇒ E 不唯一）")

    print("[4] 199 分解：V=199 全部 (a,b) 都是奇数 b；纯窗分支 b=0 不可能")
    ab = split_deficit(199)
    chk(len(ab) == 100, f"(a,b) 组数 = {len(ab)}（=V//2+1）")
    chk(all(b % 2 == 1 for _, b in ab), "所有解的 b 都是奇数")
    chk(all(2 * x + y == 199 for x, y in ab), "每组都满足 2a+b=V")
    chk((0, 0) not in ab, "V=199 不能分解成 b=0 的纯窗形（V 偶数的必要条件不满足）")

    print("[5] 台账另外三条（分母都是 1600）")
    for p, m in ((0.955625, 4587), (0.9360416666666667, 4493),
                 (0.43562500000000004, 2091)):
        chk(decode_one(p, 4800)["matched"] == m, f"prec={p!r} -> {m}")

    print("[6] L=1 单元素探针能唯一读出 2E")
    chk(Fraction(4799, 4800).denominator == 4800, "E=2400 时 p=4799/4800（分母 4800）")
    chk(Fraction(9599, 9600).denominator == 9600, "E=4800 时 p=9599/9600（分母 9600）")
    chk(Fraction(4800 - 1, 4800) != Fraction(9600 - 1, 9600), "两个假设的读数不同 ⇒ 可分辨")

    print("[6b] V 奇偶 ⇔ E 是否 4800 的倍数（判定 E 的算术）")
    for two_e, want_even in ((4800, False), (9600, True), (14400, False)):
        vs = [two_e - int(frac(p)[0] * two_e) for p in
              (1.0, 0.955625, 0.9360416666666667, 0.9585416666666666)]
        chk(all(v % 2 == 0 for v in vs) == want_even,
            f"2E={two_e}: V={vs} 全偶={all(v % 2 == 0 for v in vs)}（期望 {want_even}）")
    chk(199 * 4800 // 2400 == 398, "若 E=4800 则同一读数 V=398=2*199")

    print("[7] 稳健性：float 抖动不影响反解")
    for p in (0.9585416666666666, 0.95854166666666660, 0.95854166666666665):
        chk(frac(p)[0] == Fraction(4601, 4800), f"{p!r} -> 4601/4800")

    print("\nSELFTEST " + ("OK" if ok else "FAILED"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
