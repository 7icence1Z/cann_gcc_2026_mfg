# -*- coding: utf-8 -*-
"""v539-rotgrid：多批（bx>1）也进稠密臂 —— 逐 x 批调用 + 分块序从 px[b] 旋转。

依据（本仓已证，见 kernel L1941-1958 的证据链）：
  `RadiusScanQuery` 的活路对第 b 批的扫描序是 `[px[b], n) ++ [0, px[b])`
  （**全数组绕一圈**，不是批窗口）；而稠密臂 `RadiusGridScan` 扫的是升序 `[0, n)`。
  两者只差一个**旋转起点** ⇒ 逐批调用、把分块序起点从 0 挪到 px[b] ⇒ 逐槽同序 ⇒ 输出逐字节相同。
"""
import hashlib
import io
import shutil
from pathlib import Path

ROOT = Path("D:/cann_gcc_2026_mfg")
BASE = ROOT / "ops/radius/v511-f2cast"
OUT = ROOT / "ops/radius/v539-rotgrid"

if OUT.exists():
    shutil.rmtree(OUT)
shutil.copytree(BASE, OUT)

k = OUT / "op_kernel/radius.cpp"
t = io.open(k, encoding="utf-8").read()

# ---------------- Patch A：RadiusGridScan 加旋转起点参数 ----------------
A_OLD = """__aicore__ inline bool RadiusGridScan(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                      int64_t a0, int64_t b0, int64_t a1, int64_t b1) {"""
A_NEW = """__aicore__ inline bool RadiusGridScan(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                      int64_t a0, int64_t b0, int64_t a1, int64_t b1,
                                      int64_t rot = 0) {
    // [v539 · 本发唯一变量之二] `rot` = 分块序的**旋转起点**（默认 0 ⇒ 与基线逐字节相同）。
    //   多批（bx>1）时 golden 的扫描序是 `[px[b], n) ++ [0, px[b])`，所以分块也必须从 px[b] 绕一圈；
    //   单批（bx==1 ⇒ px[0]=0）恒 rot==0，本参数对它们不存在。"""
assert t.count(A_OLD) == 1, ("A", t.count(A_OLD))
t = t.replace(A_OLD, A_NEW)

# ---------------- Patch B：分块循环改成两段式（[rot,n) 再 [0,rot)） ----------------
B_OLD = """        for (int64_t nbase = 0; nbase < n && remain > 0; nbase += NB) {
            const int64_t valid = ((n - nbase) < NB) ? (n - nbase) : NB;"""
B_NEW = """        // [v539] 块序旋转：第一段 [rot,n)、第二段 [0,rot)，两段各按 NB 切块、互不重叠、合起来正好
        //   覆盖 [0,n) 一次。rot == 0 ⇒ nB == 0、nbase = ci*NB、hi = n ⇒ **逐字节等于原来的 for 循环**。
        const int64_t rotv = ((rot > 0) && (rot < n)) ? rot : 0;
        const int64_t nA = (n - rotv + NB - 1) / NB;
        const int64_t nB = (rotv + NB - 1) / NB;
        const int64_t nch = nA + nB;
        for (int64_t ci = 0; ci < nch && remain > 0; ++ci) {
            const int64_t nbase = (ci < nA) ? (rotv + ci * NB) : ((ci - nA) * NB);
            const int64_t chi   = (ci < nA) ? n : rotv;
            const int64_t valid = ((chi - nbase) < NB) ? (chi - nbase) : NB;"""
assert t.count(B_OLD) == 1, ("B", t.count(B_OLD))
t = t.replace(B_OLD, B_NEW)

# ---------------- Patch C：多批路由进稠密臂（逐批调用） ----------------
C_OLD = """    if (!FP16 && (!a.seg || a.bx == 1) && a.n >= 256) {"""
C_NEW = """    // ===== [v539 · 本发唯一变量之一] 多批（bx > 1）也进稠密臂：逐 x 批调用 + 旋转起点 =====
    //   为什么等价：`RadiusScanQuery` 的活路（见 L1950/L1958）把第 b 批的扫描序定为
    //   `[px[b], n) ++ [0, px[b])` —— **全数组绕一圈**（不是批窗口，证据链见 L1941-1946）。
    //   稠密臂扫的是升序 `[0, n)`，两者的**唯一差别就是起点** ⇒ 逐批调用、把块序起点换成 px[b]，
    //   收到的命中序列与标量路逐槽同序 ⇒ 输出逐字节相同。
    //   闸：bx <= 16（每次调用要重建一次 2048 项偏移表 ≈ 5 us/核，bx 太大不划算 ⇒ 交回标量老路）。
    //   失败簇：`RadiusGridScan` 只在 UB 预算闸上 return false，那是**编译期常量**决定的
    //   ⇒ 要么每批都成、要么第一批就 false ⇒ 半路 false 时下面的标量路会把全部槽重写一遍（覆盖式，安全）。
    if (a.seg && a.bx > 1 && a.bx <= 16 && a.n >= 256) {
        int64_t qlo = qs0;
        bool okall = true;
        for (int64_t b = 0; b < a.by && qlo < qs1; ++b) {
            int64_t qhi = a.py[b + 1];
            if (qhi > qs1) { qhi = qs1; }
            if (qhi <= qlo) { continue; }
            const int64_t be = (b < a.bx) ? b : (a.bx - 1);
            const int64_t rotp = a.px[be];
            okall = FP16 ? RadiusGridScan<DD, true>(a, qlo, qhi, a0, b0, a1, b1, rotp)
                         : RadiusGridScan<DD, false>(a, qlo, qhi, a0, b0, a1, b1, rotp);
            if (!okall) { break; }
            qlo = qhi;
        }
        if (okall) { return; }
    }
    if (!FP16 && (!a.seg || a.bx == 1) && a.n >= 256) {"""
assert t.count(C_OLD) == 1, ("C", t.count(C_OLD))
t = t.replace(C_OLD, C_NEW)

io.open(k, "w", encoding="utf-8", newline="\n").write(t)

km = hashlib.md5(k.read_bytes().replace(b"\r\n", b"\n")).hexdigest().upper()
bkm = hashlib.md5((BASE / "op_kernel/radius.cpp").read_bytes().replace(b"\r\n", b"\n")).hexdigest().upper()
print("kernel", km, "v511", bkm, "SAME" if km == bkm else "DIFF")
print("lines", len(t.split("\n")))
