# -*- coding: utf-8 -*-
"""ptr_x 不铺满 [0,N) 时，closed 闭窗与 full 全量窗是否分岔？—— 机制验证脚本（只读，不改任何文件）

三个子实验：
  A. 头部缺失：px = [3, N]     —— `_check_ptr` 是否放行？
  B. 尾部缺失：px = [0, N-3]   —— `_check_ptr` 是否放行？
  C. 对照：    px = [0, N]     —— 应当 0 差

判读口径与报告一致：逐元素（D = 2E，E = m*k），row0 恒等于 i 所以差异全部落在 row1，
一个"命中槽 vs 空槽"的差 = 2 个元素，一个"两边都命中但 j 不同"的差 = 1 个元素。
"""
import sys
import io

sys.path.insert(0, r"D:\cann_gcc_2026_mfg\tools")
import numpy as np
import radius_ref as R

LOG = r"D:\cann_gcc_2026_mfg\build\v173bug\ptr_cover_probe.log"
_buf = []
_orig_stdout = sys.stdout


class Tee(object):
    def write(self, s):
        _buf.append(s)
        try:
            sys.__stdout__.write(s.encode("ascii", "replace").decode("ascii"))
        except Exception:
            pass

    def flush(self):
        pass


def emit(s=""):
    sys.stdout.write(s + "\n")


def mk(n_pts, r, k, px, py=None, spacing=1.0):
    """n_pts 个共线点，x == y（同一点集）；ign=False ⇒ excl='attr' 退化为 none。"""
    pts = np.array([[j * spacing, 0.0] for j in range(n_pts)], dtype=np.float32)
    return R._mk_case(pts, pts, r, k, px, py if py is not None else [0, n_pts])


def cmp_two(c, label, bypass):
    """返回 (元素差, 槽差, 槽明细)。"""
    old = R._check_ptr
    if bypass:
        R._check_ptr = lambda *a, **kw: None
    try:
        a = R.golden(c, 'closed-attr-global-scan')
        b = R.golden(c, 'full-attr-global-scan')
    finally:
        R._check_ptr = old
    el = int((a != b).sum())
    slot_diff = int((a != b).reshape(2, -1).any(axis=0).sum())
    detail = []
    E = a.shape[1]
    for s in range(E):
        if a[0, s] != b[0, s] or a[1, s] != b[1, s]:
            detail.append((s, int(a[0, s]), int(a[1, s]), int(b[0, s]), int(b[1, s])))
    emit("  %-22s E=%-4d 元素差=%-5d 槽差=%-4d  D=2E=%d" % (label, E, el, slot_diff, 2 * E))
    if detail and len(detail) <= 8:
        for s, a0, a1, b0, b1 in detail:
            emit("       slot %-3d  closed=(%d,%d)  full=(%d,%d)" % (s, a0, a1, b0, b1))
    return el, slot_diff, detail, int(a.shape[1])


def main():
    sys.stdout = Tee()
    emit("=== ptr_cover_probe  %s" % "build/v173bug/ptr_cover_probe.py")
    import hashlib
    emit("radius_ref.py = %s" % R.__file__)
    emit("radius_ref.py md5 = %s" % hashlib.md5(open(R.__file__, "rb").read()).hexdigest())
    emit("")

    # ---------- 0. _check_ptr 的放行边界 ----------
    src = io.open(R.__file__, encoding="utf-8").read().splitlines()
    emit("=== 0. _check_ptr 的放行边界（tools/radius_ref.py:312-317）")
    for ln in range(311, 318):
        emit("  %d: %s" % (ln + 1, src[ln]))
    emit("  gold 在 L358/L359 对 ptr_x/ptr_y 各调一次 _check_ptr ⇒ 它自己就会拦。")
    emit("")

    N = 12
    for name, px in (("A 头部缺失 px=[3,12]", [3, N]),
                     ("B 尾部缺失 px=[0,9]", [0, N - 3]),
                     ("C 对照    px=[0,12]", [0, N])):
        c = mk(N, 1.5, 32, px)
        try:
            R._check_ptr(np.asarray(px, dtype=np.int64), N, 'ptr_x')
            emit("  %-22s _check_ptr: 放行" % name)
        except Exception as e:
            emit("  %-22s _check_ptr: 拦下 -> %s" % (name, str(e).splitlines()[0]))
    emit("")

    # ---------- 1. 机制：稀疏数据（每查询只有 ~3 个邻居，k=32 远未填满）----------
    emit("=== 1. 机制验证：稀疏共线点，N=12, M=12, r=1.5, k=32（贴判题用例 1 的稀疏度：填 291/2400 槽）")
    res = {}
    for name, px, bypass in (("A 头部缺失 3 点", [3, N], False),
                             ("B 尾部缺失 3 点", [0, N - 3], True),
                             ("C 对照 [0,12]", [0, N], False)):
        c = mk(N, 1.5, 32, px)
        el, sd, det, E = cmp_two(c, name, bypass)
        res[name] = (el, sd, E)
    emit("")

    # ---------- 2. 密度敏感性：k=2 时尾部缺失是否还分岔 ----------
    emit("=== 2. 密度敏感性：同一份点云改成 k=2（每查询的真实邻居 ≤3 个，仍留余量）")
    for name, px, bypass in (("A 头部缺失 k=2", [3, N], False),
                             ("B 尾部缺失 k=2", [0, N - 3], True)):
        c = mk(N, 1.5, 2, px)
        cmp_two(c, name, bypass)
    emit("")

    # ---------- 3. 公式核对 ----------
    emit("=== 3. 掉元素数算式核对")
    emit("  设查询 i 在【被切掉的那一段】里的命中个数为 h_i，该查询实际填满的槽数为 f_i（≤K）：")
    emit("    掉槽数 = Σ_i min(h_i, f_i)；每个掉槽若 golden 有命中而我们空着 ⇒ 2 元素，")
    emit("    若两边都命中但 j 不同 ⇒ 1 元素。")
    emit("  头部缺失：被切掉的一段 = [0, px0)；尾部缺失：被切掉的一段 = [px[bx], N)。")
    for name in ("A 头部缺失 3 点", "B 尾部缺失 3 点", "C 对照 [0,12]"):
        el, sd, E = res[name]
        if sd:
            emit("  %-18s 实测 元素差=%-3d 槽差=%-3d ⇒ 平均每槽 %.2f 元素（=1 ⇒ 两边都命中只是 j 不同）"
                 % (name, el, sd, el / float(sd)))
        else:
            emit("  %-18s 实测 0 差" % name)
    emit("")

    # ---------- 4. 结论 ----------
    elA = res["A 头部缺失 3 点"][0]
    elB = res["B 尾部缺失 3 点"][0]
    elC = res["C 对照 [0,12]"][0]
    emit("=== 4. 结论")
    emit("  头部缺失 A 分岔 = %s（元素差 %d）" % (elA > 0, elA))
    emit("  尾部缺失 B 分岔 = %s（元素差 %d；注意需绕过 _check_ptr 才能算）" % (elB > 0, elB))
    emit("  对照     C 分岔 = %s（元素差 %d）" % (elC > 0, elC))
    emit("  ⇒ 两种缺失都会让闭窗与全量窗分岔，机制成立；但两者都被题面 L519/L551 显式禁止。")

    sys.stdout = _orig_stdout
    with io.open(LOG, "w", encoding="utf-8", newline="\n") as f:
        f.write("".join(_buf))
    print("written", LOG)


if __name__ == "__main__":
    main()
