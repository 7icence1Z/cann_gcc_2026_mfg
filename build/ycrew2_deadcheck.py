#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""ycrew2 静态死因核验（只读既有包，不生成、不改任何文件）。

用途：把「y 的 3 次 GM 标量读 → 一次平面读」这个任务的死因做成机器可校验的断言。
跑法： python -X utf8 -B build/ycrew2_deadcheck.py [包名]
      默认包 = v2335-us4-fma（判题基线，kernel md5 6c4387b2b496c7750af718932ce9b9d9）

四条断言（对应交接第一步的四问）：
  A. L1416-1418 读的是 a.y（查询坐标），逐查询只 2 条（DD==2 专用），不是 3 条。
  B. 宿主函数是 RadiusTile4Scan（不是 GridScan/SmallDirect），且 L1266 对 DD!=2 直接 return false
     ⇒ c1/c7（D=3）碰不到这个站点。
  C. 该读已经在块循环 for(nbase…) 之外（per query 一次），没有可 hoist 的收益。
  D. c1/c7 的真身臂 RadiusSmallDirect 已有整段 y 的 DataCopyPad → UB，逐查询走 GetValue；
     并按 c1 精确形状算 yUb（ynd = nq*DD <= YN=384）⇒ c1 的 y 代价已是 3*7.4 而非 3*73。
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PKG = sys.argv[1] if len(sys.argv) > 1 else "v2335-us4-fma"
KER = ROOT / "ops" / "radius" / PKG / "op_kernel" / "radius.cpp"

# 判题 c1 精确形状（build/fma5_probe.py L98 与 build/nqbug_probe.py L89 两处一致）
C1 = {"name": "c1", "n": 2048, "m": 75, "k": 32, "DD": 3, "fp16": True}
YN = 384  # RadiusSmallDirect L2401


def fail(msg):
    print("[FAIL] " + msg)
    return 1


def main():
    if not KER.is_file():
        return fail("kernel 不存在: %s" % KER)
    raw = KER.read_bytes()
    txt = raw.decode("utf-8", errors="replace")
    lines = txt.split("\n")
    ok = 0

    def at(n):
        return lines[n - 1] if 1 <= n <= len(lines) else ""

    # ---------- A. L1416-1418 的逐字内容 ----------
    a = [at(1416), at(1417), at(1418)]
    if "a.y" not in a[0] or "yf[0]" not in a[1] or "yf[1]" not in a[2]:
        return fail("A: L1416-1418 不是预期的 yf[0]/yf[1] 两条读:\n" + "\n".join(a))
    n_reads = sum(1 for s in a if re.search(r"yf\[\d\]", s))
    if n_reads != 2:
        return fail("A: 该站点读次数 = %d，预期 2" % n_reads)
    if any("yf[2]" in s or "qy2" in s for s in a):
        return fail("A: 该站点出现第 3 条读")
    print("[ok  ] A: L1416-1418 = a.y 的 2 条 GM 标量读（%s）" % KER.name)
    ok += 1

    # ---------- B. 宿主函数 = RadiusTile4Scan，且 DD!=2 直接拒 ----------
    def enclosing_func(n):
        for i in range(n - 1, 0, -1):
            if re.search(r"\bbool\s+(Radius\w+)\s*\(", at(i)):
                return i, re.match(r".*?\bbool\s+(Radius\w+)\s*\(", at(i)).group(1)
        return None, None

    fl, fname = enclosing_func(1416)
    if fname != "RadiusTile4Scan":
        return fail("B: L1416 的宿主函数 = %s（预期 RadiusTile4Scan，L%d）" % (fname, fl or -1))
    # L1266 的 DD 门
    gate = at(1266)
    if "DD != 2" not in gate:
        return fail("B: L1266 不是 DD!=2 的门: %s" % gate.strip())
    if C1["DD"] == 3:
        print("[ok  ] B: L1416 宿主 = RadiusTile4Scan(L%d)；L1266 对 DD!=2 return false" % fl)
        print("        ⇒ c1/c7（D=3）结构性不可达；c6（D=2）才是本站点的主人（msroof_REPORT L51 同结论）")
        ok += 1

    # ---------- C. 读在块循环之外 ----------
    i_q = None
    for i in range(1400, 1420):
        if re.search(r"for\s*\(\s*int64_t\s+q\s*=", at(i)):
            i_q = i
    i_nb = None
    for i in range(1420, 1440):
        if re.search(r"for\s*\(\s*int64_t\s+nbase\s*=", at(i)):
            i_nb = i
    if not (i_q and i_nb and i_q < 1416 < i_nb):
        return fail("C: 未能确认 q 循环(%s) < L1416 < nbase 循环(%s)" % (i_q, i_nb))
    print("[ok  ] C: L1416 在 `for(q<cnq)`(L%d) 内、`for(nbase)`(L%d) 之外 ⇒ per query 一次，"
          "跨块迭代不变，无 hoist 收益" % (i_q, i_nb))
    ok += 1

    # ---------- D. SmallDirect 已有整段 y 的 UB 搬运 ----------
    seg = "\n".join(lines[2300:2700])
    checks = {
        "yUb 表达式": r"const\s+bool\s+yUb\s*=\s*\(yby\s*>\s*0u\)\s*&&\s*\(ynd\s*<=\s*YN\)",
        "y 的 DataCopyPad": r"DataCopyPad\(rawY,\s*gyf,\s*ycp,\s*padY\)",
        "逐查询 UB 读": r"rawY\.GetValue\(yb",
        "DD==3 的第三条也走 UB": r"rawY\.GetValue\(yb\s*\+\s*2u\)",
    }
    miss = [k for k, pat in checks.items() if not re.search(pat, seg)]
    if miss:
        return fail("D: RadiusSmallDirect 缺 %s（说明本包不是已做过的那一版）" % miss)
    mYN = re.search(r"constexpr\s+uint32_t\s+YN\s*=\s*(\d+)u", "\n".join(lines[2390:2410]))
    yn = int(mYN.group(1)) if mYN else YN
    nq_max = C1["m"]  # 最坏情形：整核拿全部查询（实际 blockDim=20 时 nq≈4）
    ynd = nq_max * C1["DD"]
    if ynd > yn:
        return fail("D: c1 的 ynd=%d > YN=%d，结论反转（需要重新算）" % (ynd, yn))
    print("[ok  ] D: RadiusSmallDirect 已有 yUb + DataCopyPad(rawY) + GetValue；"
          "c1: nq<=%d, DD=%d ⇒ ynd<=%d <= YN=%d ⇒ yUb 恒真" % (nq_max, C1["DD"], ynd, yn))
    print("        ⇒ c1 的 y 代价 = 3 x UB标量读(7.4) = %.1f cycle，不是 3 x 73 = 219" % (3 * 7.4))
    ok += 1

    # ---------- 汇总 ----------
    gain = 2 * (73.0 - 7.4)  # 仅 c6：2 条 GM -> 2 条 UB
    print("")
    print("A/B/C/D = %d/4 ok" % ok)
    print("[结论] c1/c7 可省 = 0（219 早在 v2054 兑现为 22.2）；唯一活站点 c6 = 2x73 = 146 cycle/查询"
          " < 150 停手阈值；即便做对，省 %.0f cycle ≈ 机体 14.8%% ≈ +0.10 均分 < +0.5 门。"
          % gain)
    print("[判定] 按算术即死 —— 不建 v2371-yplane。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
