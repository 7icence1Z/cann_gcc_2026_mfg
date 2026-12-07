# -*- coding: utf-8 -*-
r"""v881-nb4k = v870-slim-mech 的**唯一变量**：`RadiusGridScan` 的 `NB` 加一档 4096
（门 = 每核 `(qs1-qs0)*a.k > 1000`）。

血统：`ops/radius/v870-slim-mech`（整目录复制）。本脚本只做三件事：
  ① 复制 → ② 只替换 `NB` 那两行为三行（含 4096 档在最外层）→ ③ 自检"除该处外逐行逐字节相同"。
另外打印本炮要写进 NOTES 的两组**静态算术**（UB 布局账 / `Gather` 字节偏移上限），
防止 NOTES 里的数字靠手算。

用法：
    python -X utf8 -B build\_mk881.py            # 造包 + 自检 + 打印算术表
    python -X utf8 -B build\_mk881.py --table    # 只打印算术表
"""
import hashlib
import pathlib
import shutil
import sys

SRC = pathlib.Path("ops/radius/v870-slim-mech")
DST = pathlib.Path("ops/radius/v881-nb4k")

OLD = """    const int64_t NB  = ((DD == 2) && (!FP16) && (a.k < 64)) ? (int64_t)512
                                                           : (int64_t)GrdChunk<DD>::NB;
"""

NEW = """    // ===== [v881 · 本包唯一变量] NB 加 "ms 档 4096"（门 = 每核 `(qs1-qs0)*a.k > 1000`）=====
    //   4096 档必须在最外层：否则 c6 的 512 档会先把 ms 档截走。
    const int64_t NB = ((qs1 - qs0) * a.k > (int64_t)1000) ? (int64_t)4096
                     : (((DD == 2) && (!FP16) && (a.k < 64)) ? (int64_t)512
                                                             : (int64_t)GrdChunk<DD>::NB);
"""

QM = 512
WSLOT = 4096
UB_GATE = 188 * 1024      # radius.cpp L987 的闸


def align64(x):
    return (x + 63) & ~63


def layout(dd, fp16, nb):
    """逐字复算 radius.cpp L957-L989 的静态布局账。"""
    cur = 0
    lv_mk = ((nb // 8) + 32 + 31) // 32 * 32
    cur = align64(cur + lv_mk)                     # oMK
    cur = align64(cur + nb * 4)                    # oC0
    cur = align64(cur + nb * 4)                    # oC1
    cur = align64(cur + (nb if dd == 3 else 1) * 4)  # oC2
    cur = align64(cur + nb * 4)                    # oD2
    cur = align64(cur + nb * 4)                    # oTT (sel 复用)
    cur = align64(cur + nb * 4)                    # oIX (保留空槽)
    cur = align64(cur + nb * 4)                    # oIXB 字节偏移表
    cur = align64(cur + nb * dd * 4)               # oRAW
    cur = align64(cur + (nb * dd * 2 if fp16 else 0))   # oRAWH
    cur = align64(cur + QM * 4)                    # oQY0
    cur = align64(cur + QM * 4)                    # oQY1
    cur = align64(cur + (QM if dd == 3 else 1) * 4)  # oQY2
    cur = align64(cur + QM * 4)                    # oQCT
    cur = align64(cur + QM * 4)                    # oQFL
    ub_end = cur
    w_end = align64(ub_end) + 2 * WSLOT * 8        # oW0/oW1（攒批缓冲）
    return lv_mk, ub_end, w_end


def table():
    print("=" * 104)
    print("[A] UB 静态布局账（逐字复算 radius.cpp L957-L989；闸 = ubEnd > 188*1024 = %d 时 return false）" % UB_GATE)
    print("    DD fp16    NB    LV_MK    ubEnd   ubOK    wEnd(攒批)  wOK   Gather 字节偏移上限 (NB-1)*DD*4")
    for dd in (2, 3):
        for fp16 in (False, True):
            for nb in (512, 2048, 4096):
                lv, ub, we = layout(dd, fp16, nb)
                print("    %d  %-5s %5d  %6d  %7d   %-5s  %9d   %-5s  %6d B"
                      % (dd, "Y" if fp16 else "N", nb, lv, ub,
                         "ok" if ub <= UB_GATE else "FALSE", we,
                         "ok" if we <= UB_GATE else "off", (nb - 1) * dd * 4))
    print("  已证上限注释（L893）= 2047*12 = %d B（v332 NB=2048）；147 炮炸点 4864/3840 ⇒ 38904 / 46068 B" % (2047 * 12))
    print("=" * 104)


def nb_of(dd, fp16, qs1_qs0, k):
    """逐字复算本包的 NB 三档（L949-953）。"""
    if qs1_qs0 * k > 1000:
        return 4096
    if dd == 2 and not fp16 and k < 64:
        return 512
    return 2048


def arm_worth(n, m):
    """radius.cpp L1772 的 cells 臂完整价差判据（>0 才进臂）。"""
    return n * (0.156 - 6.0 / 128.0) - 1400.0 - n * 128.0 / m


def cells_gate(m, n, k, anomaly=""):
    """L1676-L1678 的进臂闸（能静态判的都判了；返回值: True=进臂, False=不进, None=算不出）。"""
    if m is None or n is None or k is None:
        return None
    if m < 512 or m > 65536 or n < 1024 or n > 0x1000000 or k <= 0 or (k & 7):
        return False
    return arm_worth(n, m) > 0.0


def cells():
    BN = 40          # 判题机 AIV 核数（AGENTS §0 记 blockDim=40）
    print("=" * 112)
    print("[B] 判题 8 格：`(qs1-qs0)*a.k`（每核负载）与 NB 取值。已知量全部来自 AGENTS §0.3 与本仓代码事实。")
    print("    格  dd fp16   n            m      k       cells臂             perCore≈(m/40)*k   NB@v881")
    rows = [
        ("c1", 3, False, None, 75, 63, "不进（m=75 < 512，L1676 直接拒）", "≤126（k<64）"),
        ("c2", 3, False, None, None, None, "不进（bx>1 ⇒ seg ⇒ 不进本向量分支）", "-"),
        ("c3", 2, True, 16384, 1500, 64, "不进（armWorth=16384·0.109125−1400−16384·128/1500 = −1010 < 0）", "37.5k ≥ 2400（k≥64）"),
        ("c4", 2, False, 20480, None, 64, "进（v867 判题读数证明 RadiusCellExact 在 c4 执行）", "算不出（m 未测）"),
        ("c5", 3, True, 61440, 5100, 64, "进（armWorth=+3760；v867 判题 c5 302.6→266.3 µs 只可能来自 RadiusCellExact）", "≈8160（128×64）"),
        ("c6", 2, False, 8191, None, 32, "不进（n<8192 ⇒ armWorth ≤ 894−1400 = −506 < 0，与 m 无关）", "算不出（m/k 未测）"),
        ("c7", 3, True, None, 75, 63, "不进（m=75 < 512）", "≤126（k<64）"),
        ("c8", None, True, None, None, None, "不进（by>1 ⇒ seg）", "-"),
    ]
    for (nm, dd, fp16, n, m, k, verdict, per) in rows:
        if dd is None:
            print("    %-3s  --  --    %-12s %-6s %-7s %-30s  %-18s  --" % (nm, "-", "-", "-", verdict, per))
            continue
        per_n = None if "算不出" in per else None
        nb = "-"
        if per.startswith("≈"):
            nb = str(nb_of(dd, fp16, 128, k))
        elif per.startswith("37.5"):
            nb = str(nb_of(dd, fp16, 37.5, k))
        elif per.startswith("≤126"):
            nb = "%d（不变）" % nb_of(dd, fp16, 1, k)
        if verdict.startswith("进"):
            nb = "（不执行）"
        print("    %-3s  %d   %-5s %-12s %-6s %-7s %-30s  %-18s  %s"
              % (nm, dd, "Y" if fp16 else "N", n if n is not None else "?",
                 m if m is not None else "?",
                 ("%d" % k) if k is not None else ("<64" if nm in ("c1", "c7") else "?"),
                 verdict, per, nb))
        _ = per_n
    print("    ⇒ **确定被门打中的只有 c3**（NB 2048 → 4096）；c6 取决于未测的 m/k；c4/c5 结构上到不了本函数。")
    print("=" * 112)
    print("[C] 29 用例套件里真正吃到 NB=4096 的用例（bn=1 ⇒ qs1-qs0 = m；逐字复算 L949-953）")
    import re
    src = pathlib.Path("build/_suite_vec.py").read_text(encoding="utf-8", errors="replace")
    hit = 0
    for mm in re.finditer(r"\('([\w-]+)',\s*(\d+),\s*(\d+),\s*(\d+),\s*(\d+),", src):
        name, n, m, dd, k = mm.group(1), int(mm.group(2)), int(mm.group(3)), int(mm.group(4)), int(mm.group(5))
        fp16 = "f16" in src[mm.end():mm.end() + 40]
        nb = nb_of(dd, fp16, m, k)
        if nb == 4096:
            hit += 1
            ub = layout(dd, fp16, 4096)[1]
            print("    %-22s dd=%d fp16=%-3s m*k=%6d ⇒ NB=4096  ubEnd=%6d %s  Gather 上限 %5d B"
                  % (name, dd, "Y" if fp16 else "N", m * k, ub,
                     "ok  " if ub <= UB_GATE else "UB闸 FALSE（退回收敛臂）", 4095 * dd * 4))
    print("    合计 %d / 29 个用例真的走 NB=4096 ⇒ 新路径**不是死码**，且 dd=3/fp16 那条 fail-closed 支路也被跑到。" % hit)
    print("=" * 112)


def main():
    if "--table" in sys.argv:
        table()
        cells()
        return 0
    if "--cells" in sys.argv:
        cells()
        return 0
    if DST.exists():
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    p = DST / "op_kernel/radius.cpp"
    old_txt = p.read_text(encoding="utf-8")
    assert old_txt.count(OLD) == 1, "父包 NB 两行的形态与预期不符（count=%d）" % old_txt.count(OLD)
    new_txt = old_txt.replace(OLD, NEW)
    p.write_text(new_txt, encoding="utf-8", newline="\n")

    b_new = p.read_bytes()
    b_old = (SRC / "op_kernel/radius.cpp").read_bytes()

    # ---- 自检：除 NB 那两行之外，其余行逐行相同 ----
    a = old_txt.split("\n")
    c = new_txt.split("\n")
    i = 0
    while i < min(len(a), len(c)) and a[i] == c[i]:
        i += 1
    j = 0
    while j < min(len(a), len(c)) - i and a[len(a) - 1 - j] == c[len(c) - 1 - j]:
        j += 1
    changed_old = a[i:len(a) - j]
    changed_new = c[i:len(c) - j]
    print("改动窗口：父包 L%d..L%d → 本包 L%d..L%d" % (i + 1, len(a) - j, i + 1, len(c) - j))
    print("  父包原文 (%d 行):" % len(changed_old))
    for l in changed_old:
        print("    |" + l)
    print("  本包新文 (%d 行):" % len(changed_new))
    for l in changed_new:
        print("    |" + l)

    # 除该窗口外必须逐行相同
    ok = (a[:i] == c[:i]) and (a[len(a) - j:] == c[len(c) - j:])
    print("除改动窗口外逐行逐字节相同:", ok)
    assert ok

    print("")
    print("v870 %d B | 本包 %d B | 净 %+d B  (上限 134 104 B ⇒ %s)"
          % (len(b_old), len(b_new), len(b_new) - len(b_old),
             "OK" if len(b_new) <= 134104 else "超"))
    print("CRLF %d  |  md5 %s" % (b_new.count(b"\r\n"), hashlib.md5(b_new).hexdigest().upper()))
    print("整包文件 md5：")
    tot = 0
    for f in sorted(DST.rglob("*")):
        if f.is_file():
            d = f.read_bytes()
            tot += len(d)
            print("  %-24s %7d B  %s  CRLF=%d"
                  % (str(f.relative_to(DST)).replace("\\", "/"), len(d),
                     hashlib.md5(d).hexdigest().upper(), d.count(b"\r\n")))
    print("  整包合计 %d B" % tot)
    print("")
    table()
    return 0


if __name__ == "__main__":
    sys.exit(main())
