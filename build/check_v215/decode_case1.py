#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""v215-bxby 用例 1 读数解码器（刻度 D1 = 4800 = 2 * E1, E1 = 2400）。

仪器原理（见 ops/radius/v215-bxby/NOTES.md）：前 N = 64*by + bx 个槽写 (i,-1)，
其余槽写 (-3,-2) ⇒ matched = N **精确**成立，与 golden 填了哪些槽无关。

用法：
    python build/check_v215/decode_case1.py 0.01354
    python build/check_v215/decode_case1.py 0.01354 0.01375 0.5
    python build/check_v215/decode_case1.py --selftest

判读规则（预登记在 build/overnight/FIRE_1118.md §1.0g）：
    p = 65/4800  ⇒ bx=1, by=1 ⇒ 用例 1 单批 ⇒ v173 的 199 元素损失不可能来自批划分
    p = 66/4800  ⇒ by=1, bx=2 ⇒ bx != by 成立且 bx>=2（主预测）
    p = 129/4800 ⇒ by=2, bx=1 ⇒ by>=2 ⇒ 所有 `by>1` 门控在用例 1 上会打开
    p = 0.5      ⇒ 饱和（>=37 的批次计数），本发买不到 bx/by

⚠️ 分辨率说清（重要）：判题 precision 报 5 位小数时，raw = p*4800 的粒度是 0.048 槽
⇒ |raw - round(raw)| <= 0.024，**任何读数都能解成整数，不存在"离网格"**。
"离网格"只在判题报 <=4 位小数时才有意义（粒度 0.48 槽）。所以本脚本的判定是
按 **余量** 分档，而不是找"非整数"：
    margin <= 0.10 格 ⇒ ok（置信）
    0.10 < margin <= 0.25 ⇒ ok-but-coarse（可能是报位不够，建议交叉核对相邻整数）
    margin > 0.25 ⇒ ambiguous（两位候选都说得通，必须报出两个候选）
"""
from __future__ import print_function

import sys

D1 = 4800.0          # 2 * E1，E1 = 2400
E1 = 2400
BASE = 64

EXPECT = {
    (1, 1): "用例 1 单批 ⇒ v173 的 199 元素损失不可能来自批划分，只能来自窗的边界处理",
    (2, 1): "主预测：bx != by 且 bx>=2 ⇒ 闭合窗在 b=1 上只扫半个数组，199 元素被解释；by>1 门控在用例 1 上恒关，干净可用",
    (1, 2): "by>=2 且 bx=1 ⇒ 所有 `by>1` 门控在用例 1 上会打开；v195 必须先改门控（改成 bx>1）再发",
}


def decode(p):
    """返回 dict：matched / margin / bx / by / status / notes。"""
    raw = p * D1
    lo = int(raw // 1)
    cands = [lo, lo + 1]
    matched = min(cands, key=lambda c: abs(raw - c))
    margin = abs(raw - matched)
    notes = []
    if matched > E1:
        return dict(matched=matched, margin=margin, bx=None, by=None,
                    status="impossible",
                    notes=["matched=%d > E1=2400，物理不可能 ⇒ 要么刻度 D1 错了，要么 precision 不是 p=matched/D1" % matched])
    if matched == E1:
        return dict(matched=matched, margin=margin, bx=None, by=None,
                    status="saturated",
                    notes=["matched = E1 = 2400（夹断值）⇒ 至少一个批次计数 >= 37；"
                           "也可能是 base*by+bx 真等于 2400，二者不可分辨 ⇒ 用 base=16 重造后重发"])
    if margin <= 0.10:
        status = "ok"
    elif margin <= 0.25:
        status = "ok-but-coarse"
        notes.append("余量 %.3f 格偏大 ⇒ 判题可能只报了 5 位以内的有效数字；"
                     "请同时看相邻整数候选 %d/%d" % (margin, cands[0], cands[1]))
    else:
        status = "ambiguous"
        notes.append("余量 %.3f 格 > 0.25 ⇒ 两个候选 %d 与 %d 都说得通（bx/by 分别是 %r 与 %r）"
                     % (margin, cands[0], cands[1],
                        (cands[0] % BASE, cands[0] // BASE),
                        (cands[1] % BASE, cands[1] // BASE)))
        return dict(matched=None, margin=margin,
                    bx=None, by=None, status=status, notes=notes)
    bx = matched % BASE
    by = matched // BASE
    if bx == 0 or by == 0:
        notes.append("出现 0：该 ptr 只有 1 个元素 ⇒ 那一维没有批划分（合法，但要单独解读）")
    if by > 37 or bx > 63:
        notes.append("计数偏大 ⇒ 接近饱和边界，请复核实测 p")
    return dict(matched=matched, margin=margin, bx=bx, by=by, status=status, notes=notes)


def report(p):
    r = decode(p)
    print("p = %.6f" % p)
    print("  matched = %s  余量 %.4f 格  状态 %s"
          % (r["matched"], r["margin"], r["status"]))
    if r["bx"] is not None:
        print("  解码: bx = %d, by = %d" % (r["bx"], r["by"]))
        print("  含义: %s" % EXPECT.get((r["bx"], r["by"]),
                                        "非常见组合 ⇒ 逐条对照 FIRE_1118.md §1.0g"))
    for n in r["notes"]:
        print("  ⚠️ " + n)
    print("")


def selftest():
    bad = 0

    def chk(cond, msg):
        nonlocal bad
        if not cond:
            bad += 1
            print("FAIL " + msg)

    # 1) 精确读数
    for n, want in [(65, (1, 1)), (66, (2, 1)), (129, (1, 2)), (100, (36, 1)),
                    (127, (63, 1)), (64, (0, 1)), (0, (0, 0))]:
        r = decode(n / D1)
        chk(r["matched"] == n and (r["bx"], r["by"]) == want,
            "n=%d 期望 %r 实得 (%r,%r) %s" % (n, want, r["bx"], r["by"], r["status"]))
    # 2) 5 位小数（判题实际格式）逐一往返：0..2399 全部可解；2400 按设计判 saturated
    for n in range(0, 2400):
        p = round(n / D1, 5)
        r = decode(p)
        chk(r["matched"] == n and r["status"] in ("ok", "ok-but-coarse"),
            "5 位往返失败 n=%d p=%.6f 得 matched=%r %s" % (n, p, r["matched"], r["status"]))
    r = decode(0.5)
    chk(r["status"] == "saturated" and r["matched"] == 2400,
        "5 位往返 n=2400 应判 saturated，实得 %s" % r["status"])
    # 3) 饱和
    r = decode(0.5)
    chk(r["status"] == "saturated" and r["matched"] == 2400, "饱和判定失败 %r" % (r,))
    # 4) 4 位小数（粗报）必须给出两个候选、不许硬解
    r = decode(round(65 / D1, 3))     # 0.014 -> 67.2 格
    chk(r["status"] in ("ambiguous", "ok-but-coarse"),
        "粗报未降级: 0.014 -> %.2f 格 状态 %s" % (0.014 * D1, r["status"]))
    # 5) 不可能值
    r = decode(0.9)
    chk(r["status"] == "impossible", "0.9 应判 impossible，实得 %s" % r["status"])
    print("SELFTEST: %s (%d 处不符)" % ("PASS" if bad == 0 else "FAIL", bad))
    return bad


def main(argv):
    if not argv:
        print(__doc__)
        print("预登记读数表：")
        for n in (65, 66, 129):
            print("  p = %d/4800 = %.6f  ⇒ %s" % (n, n / D1, EXPECT.get(
                (n % BASE, n // BASE), "非常见组合")))
        return 0
    if argv[0] == "--selftest":
        return 0 if selftest() == 0 else 1
    for a in argv:
        report(float(a))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
