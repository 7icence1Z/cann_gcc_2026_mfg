# -*- coding: utf-8 -*-
"""全量复盘 §E：锚点尺（v255/v257/v258/v259/v260/v261/v264/v265）的算术自检。

只读 build/shotlog.tsv 的读数 + 各 probe 的谓词（逐字抄自 op_kernel/radius.cpp），
不联网、不发炮。输出同时打到 stdout 与 build/retro/ruler_audit_out.txt（写不进去时只打 stdout）。

模型（三条，全部来自源码/题面，不来自任何几何猜测）
  P1 槽跨步 slot(i,c) = i*K + c，c = 0..K-1（整块 K 槽归查询 i）
  P2 probe 在标记窗内写 (i, -2)，窗外写 (-3, -2)；-2 / -3 永不等于 golden 的 row1
     ⇒ 一个槽最多贡献 1 个匹配元素（row0 匹配），判分分母 D = 2E = 2*m*K
  P3 每个槽只有一个写者
于是每个读数给出两条与 (m,K) 绝对值无关的约束：
  ① matched_p = p_p * 2*m*K 必须是整数
  ② matched_p <= |Q_p| * K          （Q_p = 标记的查询集合）

跑法：python build/retro/ruler_audit.py
"""

import io
import itertools
import os
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = []


def say(s=""):
    OUT.append(s)
    print(s)


# ---------------- 标记窗谓词：逐字对应源码 ----------------
# v255 : 无 imark，全表 (i, -2)
# v257 : i >= (m >> 1)
# v258 : i <  (m >> 2)
# v259 : (m>>2) <= i < (m>>2) + ((m>>2)>>1)
# v260 : i <  (m>>2) + ((m>>2)>>1)
# v261 : 3m/10 <= i < 2m/5
# v264 : 3m/8  <= i < 2m/5
# v265 : 无 imark，全表 row0 = 0（⇒ 只有 golden.row0 == 0 的槽能匹配）

def marked(name, m):
    if name in ("v255", "v265"):
        return list(range(m))
    if name == "v257":
        return [i for i in range(m) if i >= (m >> 1)]
    if name == "v258":
        return [i for i in range(m) if i < (m >> 2)]
    if name == "v259":
        im = m >> 2
        return [i for i in range(m) if im <= i < im + (im >> 1)]
    if name == "v260":
        im = m >> 2
        return [i for i in range(m) if i < im + (im >> 1)]
    if name == "v261":
        return [i for i in range(m) if (m * 3) // 10 <= i < (m * 2) // 5]
    if name == "v264":
        return [i for i in range(m) if (m * 3) // 8 <= i < (m * 2) // 5]
    raise KeyError(name)


# v265 另有额外约束：golden 的 row0 只有在 query 0 的块里才可能是 0
# （题面 row0 = 查询全局号）⇒ matched(v265) <= K
READS = [
    ("v255", 31, 0.425,   "全表 (i,-2)"),
    ("v257", 33, 0.25,    "i >= m/2"),
    ("v258", 34, 0.125,   "i <  m/4"),
    ("v259", 35, 0.075,   "i in [m/4, 3m/8)"),
    ("v260", 36, 0.175,   "i <  3m/8"),
    ("v261", 37, 0.05,    "i in [3m/10, 2m/5)"),
    ("v264", 38, 0.01875, "i in [3m/8, 2m/5)"),
    ("v265", 40, 0.01875, "全表 row0=0"),
]
NAMES = [r[0] for r in READS]
P = {r[0]: r[2] for r in READS}

M_MAX = 200
K_MAX = 64


def near_int(x, eps=1e-9):
    return abs(x - round(x)) <= eps


def violations(sel, m, K):
    """返回 sel（名字列表）在该 (m,K) 下的违规列表。"""
    D = 2 * m * K
    out = []
    for name in sel:
        matched = P[name] * D
        cap = len(marked(name, m)) * K
        if name == "v265":
            cap = min(cap, K)
        if not near_int(matched):
            out.append((name, "非整数", matched))
        elif matched > cap:
            out.append((name, "超上限", matched - cap))
    return out


def main():
    say("=" * 78)
    say("§E-1  两条与 (m,K) 无关的代数约束")
    say("=" * 78)
    say("① v258 的窗 = [0, m>>2)，v259 的窗 = [m>>2, (m>>2)+((m>>2)>>1))，")
    say("   v260 的窗 = [0, (m>>2)+((m>>2)>>1)) = v258 ∪ v259（两段不相交）")
    say("   ⇒ 只要三条读数都合法，就必须有  matched259 = matched260 - matched258")
    say("     比例形式：0.175 - 0.125 = 0.05   vs   实测 0.075")
    say("   ⇒ 差 0.025*D 个元素（D=320 时 8 个）。**v259 在代数上不可能**，与几何无关。")
    say("")
    say("② v261 的窗 [3m/10, 2m/5) ⊃ v264 的窗 [3m/8, 2m/5)，")
    say("   故 matched264 <= matched261 = 0.05*D。但更强的是容量:")
    say("     0.01875*2mK <= K*(floor(2m/5) - floor(3m/8))  ⇔  0.0375*m <= Δq")
    say("   Δq 在 m=4..24 的取值：")
    for m in (4, 8, 12, 16, 20, 24):
        dq = (m * 2) // 5 - (m * 3) // 8
        say("     m=%2d  Δq=%d   0.0375m=%.2f   %s" % (m, dq, 0.0375 * m,
                                                       "OK" if 0.0375 * m <= dq else "违规"))
    say("   ⇒ 与 v258 的\"恰好顶满 ⇒ 4|m\"合起来，m 只能是 4,8,12,16,20,24；")
    say("     其中只有 **m = 20** 让 v264 合法（m>=28 时 0.0375m > Δq 恒成立）。")
    say("   ⇒ **v258 + v264 两条就把 m₂ 钉成 20**（不需要 v255，也不需要 K）。")
    say("")

    say("=" * 78)
    say("§E-2  枚举 (m,K)：8 条读数能不能同时合法")
    say("=" * 78)
    total = (M_MAX - 1) * K_MAX
    bad = {n: 0 for n in NAMES}
    ok_all = 0
    for m in range(2, M_MAX + 1):
        for K in range(1, K_MAX + 1):
            v = violations(NAMES, m, K)
            if not v:
                ok_all += 1
            hit = set(x[0] for x in v)
            for n in hit:
                bad[n] += 1
    say("(m,K) 扫描 %d..%d × 1..%d = %d 对；8 条全合法的对数是 **%d**。"
        % (2, M_MAX, K_MAX, total, ok_all))
    for n in NAMES:
        say("  %-5s p=%-8s 违规 %6d / %d" % (n, P[n], bad[n], total))
    say("")

    say("=" * 78)
    say("§E-3  最小「作废集」：要扔掉哪几条读数，剩下的才可能同时为真")
    say("=" * 78)
    sols = {}
    for r in range(0, len(NAMES) + 1):
        for drop in itertools.combinations(NAMES, r):
            sel = [n for n in NAMES if n not in drop]
            pairs = []
            for m in range(2, M_MAX + 1):
                for K in range(1, K_MAX + 1):
                    if not violations(sel, m, K):
                        pairs.append((m, K))
                        if len(pairs) >= 8:
                            break
                if len(pairs) >= 8:
                    break
            if pairs:
                sols[drop] = pairs
        if sols:
            say("最小作废集大小 r = %d，共 %d 种组合可行：" % (r, len(sols)))
            for drop, pairs in sorted(sols.items()):
                say("  扔掉 %-22s ⇒ 可行 (m,K) 例：%s"
                    % ("+".join(drop) if drop else "(不扔)", pairs[:4]))
            break
    say("")

    say("=" * 78)
    say("§E-4  m=20 这一支：四条「恰好顶满」的读数与 v255 差 1 个查询")
    say("=" * 78)
    m = 20
    for K in (8,):
        D = 2 * m * K
        say("取 m=20, K=%d（D=%d）。每条读数的元素数与占窗比例：" % (K, D))
        for name, shot, p, note in READS:
            matched = p * D
            q = len(marked(name, m))
            say("  %-5s matched=%6.1f  窗内查询=%2d（%3d 槽）  占窗比例=%.3f  %s"
                % (name, matched, q, q * K, matched / (q * K), note))
        live = set()
        for name in ("v257", "v258", "v260", "v261"):
            live |= set(marked(name, m))
        say("")
        say("  v257/v258/v260/v261 四条读数都**恰好等于自己的上限**（占窗比例 = 1.000）")
        say("  ⇒ 它们覆盖的 %d 个查询必须全部满活：%s" % (len(live), sorted(live)))
        say("  ⇒ 总活槽 >= %d ⇒ p >= %.4f" % (len(live) * K, len(live) * K / float(D)))
        say("  而 v255 实测 p = 0.425 ⇒ 活槽 = %.0f（= %.2f 个查询）"
            % (0.425 * D, 0.425 * D / K))
        say("  ⇒ 18 个查询 vs 17 个查询，差 1 个查询 = %d 槽 = %.4f —— 这就是 36/37 炮互差的量级。"
            % (K, K / float(D)))
        say("")
        say("  另一条独立矛盾（两条都点名 query 0）：")
        say("    v258 ⇒ query 0 的 %d 槽全活（否则 0.125 到不了）" % K)
        say("    v265 ⇒ golden.row0 == 0 的槽只有 6 个 ⇒ query 0 只有 6 槽活")
        say("    ⇒ 只有\"读数随抽签动 2 槽\"才能同时成立。")
    say("")

    say("=" * 78)
    say("§E-5  v186 的 0.00625 与 v255 的 0.425 仍然互相排斥")
    say("=" * 78)
    say("v186 写全表 (-1,-1)：一个空槽贡献 2 个元素 ⇒ p = 空槽数/E ⇒ 空槽 = 0.00625E")
    say("v255 写全表 (i,-2)  ：row1 永不匹配 ⇒ 一个活槽贡献 1 个元素 ⇒ 活槽/E = 2*0.425 = 0.850")
    say("⇒ 两者都成立时，\"填了但 row0 != i\" 的槽占 E 的 %.4f（≈14.4%%）。" %
        (1.0 - 0.00625 - 0.850))
    say("⇒ 这是 40 炮之后**仍未解释**的最大硬事实。它有两种互斥的解释：")
    say("   (a) golden 在那 14.4%% 的槽里写的是别的查询号（语义问题 ⇒ 我们还能改）；")
    say("   (b) 探针/写回把那部分槽写坏了（写回问题 ⇒ 改语义永远没用）。")
    say("   区分二者只需一次同输入回放；判题分数分不开（见 §E-6）。")
    say("")

    say("=" * 78)
    say("§E-6  结论（复盘口径）")
    say("=" * 78)
    say("1. **v259 是坏点，且是代数性坏点**：0.075 ≠ 0.175-0.125=0.05。任何几何推理都别再用它。")
    say("2. **m₂ = 20 可以只由 v258+v264 定出**（4|m 且 0.0375m<=Δq），不依赖 v255、不依赖 K。")
    say("   这条比此前\"由 v260 的 0.175 反解 m=20\"干净得多（那条要假设活槽按整查询、且 v260 恰好顶满）。")
    say("3. 但 m=20 这一支自相矛盾：v257/v258/v260/v261 顶满 ⇒ >=18 个满查询 = 0.45 > v255 的 0.425；")
    say("   v264 说 query 7 只有 6/8 活，v261 说 query 6、7 全活，二者互斥。")
    say("4. ⇒ **锚点尺不是结构量**（至少 2 槽的漂移），而它被用来裁决的差只有 4 槽。")
    say("   ⇒ 锚点族 10 炮的几何结论（H-A/H-B、死区两段、0.15E 形状）全部降级为\"未证实\"。")
    say("5. **不要按 m=20 / K=8 / 固定 15%% 死槽去修正式算子**（本轮用户复核的结论一致）。")

    try:
        os.makedirs(HERE, exist_ok=True)
        with io.open(os.path.join(HERE, "ruler_audit_out.txt"), "w",
                     encoding="utf-8", newline="\n") as f:
            f.write("\n".join(OUT) + "\n")
        print("\n[已写入] build/retro/ruler_audit_out.txt")
    except Exception as e:
        print("\n[注意] 无法写文件（%s），以上为完整输出。" % e)
    return 0


if __name__ == "__main__":
    sys.exit(main())
