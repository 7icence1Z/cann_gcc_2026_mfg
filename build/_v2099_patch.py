# -*- coding: utf-8 -*-
"""[v2099] 从父包 v2095-combo-qbt-us4 生成变体包 v2099-c6-csr-unlock。

只做 3 处改动：
  A. kernel：kW（c6 档）n 下界 4096 → 1024（!kW 一律不变）
  B. kernel：kW 档把 H 组（bbox + gPH + gQH = 1280 + 2*histB 字节）搬进 o1[0, ...)，
     o0 只背 SQ 组（pS*/pQ*/pCN）+ gST；!kW 逐字节保持父包布局
  C. 校验（不改码）：Stage 6 `rowB` / `u.msk` 容量
host：csr_shaped 的 kW 分支 n >= 4096 → n >= 1024（非 kW 分支不动）
tiling 两个头文件逐字节复制。
所有落盘 newline='\n'。
"""
import io
import pathlib
import shutil

ROOT = pathlib.Path(__file__).resolve().parents[1]
PAR = ROOT / "ops/radius/v2095-combo-qbt-us4"
PKG = ROOT / "ops/radius/v2099-c6-csr-unlock"

# ------------------------------------------------------------------ kernel
K = io.open(PAR / "op_kernel/radius.cpp", encoding="utf-8", newline="").read()

A_OLD = '''    if (a.n < 4096 || a.m < 1024 || a.m > 131072) { return false; }   // [v2020] 40000 → 131072
    if (a.n > 16777216) { return false; }
    if (a.n > 8388608) { return false; }
    const bool kW = ((a.k & 7) != 0);
    if (kW) {
        if (!((DD == 2) && !FP16 && a.k >= 9 && a.k <= 31 && a.n >= 4096 && a.n <= 8192)) { return false; }
    } else if (a.k < 32 || a.k > 2048) { return false; }
'''

A_NEW = '''    const bool kW = ((a.k & 7) != 0);                                 // [v2099 A] c6 档判据前置（n 下界要按 kW 分叉）
    if (kW) {
        // [v2099 改动 A] kW 的 n 下界 4096 → 1024。依据：a.n >= 1024 ⇒ npt = p1 - p0 >= 1024/40 = 25 >= 16，
        //   阶段 1 的「8 段 × 16 点抽样」至少有一段可读（尾段仍被 `p1 - st < 16 ⇒ continue` 挡住，绝不越界读 a.x）。
        if (a.n < 1024 || a.n > 8192) { return false; }
    } else {
        if (a.n < 4096 || a.n > 16777216) { return false; }
        if (a.n > 8388608) { return false; }
    }
    if (a.m < 1024 || a.m > 131072) { return false; }                 // [v2020] 40000 → 131072
    if (kW) {
        if (!((DD == 2) && !FP16 && a.k >= 9 && a.k <= 31 && a.n >= 1024 && a.n <= 8192)) { return false; }
    } else if (a.k < 32 || a.k > 2048) { return false; }
'''

B_OLD = '''    const uint64_t stB = kW ? ((4ull * (uint64_t)rst * (uint64_t)m + 31ull) & ~31ull) : 0ull;
    const uint64_t oTB = 40ull * 8ull * 4ull + 2ull * histB + (uint64_t)nqA * qStep + stB;
    uint64_t oTot = oTB + (uint64_t)npA * pSE;
    if (haloG) { oTot += 2ull * htB; }
    if (oTot + 32ull > (uint64_t)m * (uint64_t)kk * 8ull) {
        haloG = false; pSE = pStep;
        oTot = oTB + (uint64_t)npA * pSE;
        if (oTot + 32ull > (uint64_t)m * (uint64_t)kk * 8ull) { return false; }
    }
    uint64_t o = 40ull * 8ull * 4ull;            // 40 行 bbox 缓冲
    const uint64_t phOff = o; o += histB;
    const uint64_t qhOff = o; o += histB;
'''

B_NEW = '''    const uint64_t stB = kW ? ((4ull * (uint64_t)rst * (uint64_t)m + 31ull) & ~31ull) : 0ull;
    // ===== [v2099 改动 B] kW 档把阶段 1–3 专用的 H 组（bbox + gPH + gQH = 1280 + 2*histB）搬进 o1 =====
    //   生命周期：bbox 写 L3780 / 读 L3784；gPH 写 L3864 / 读 L3890；gQH 写 L3881、**最后一次读在 L3970**
    //   （阶段 3 尾部）。三者在「阶段 4 写 pSX..pQJ → syncAll #3」之后永久死亡。
    //   kW 档阶段 1–5 全程不碰 o1（阶段 5 一律写 gST），o1 直到阶段 6（syncAll #5 之后，L4552）才被写
    //   ⇒ H 组可以安稳住在 b1 = a.o1 的 [0, 1280 + 2*histB)，o0 不再背这 328 960 B。
    //   !kW 完全走父包布局（phOff/qhOff/sxOff.. 逐字节相同）。
    const uint64_t outBytes = (uint64_t)m * (uint64_t)kk * 8ull;        // o0 / o1 各自容量（两条输出行等长）
    const uint64_t hB = 40ull * 8ull * 4ull + 2ull * histB;             // H 组字节数 = 1280 + 2*histB
    const uint64_t sqF = (uint64_t)npA * pSE + (uint64_t)nqA * qStep;   // SQ 组字节数（pS* / pQ* / pCN）
    uint64_t oTot = kW ? (sqF + stB) : (hB + sqF + stB);                // o0 侧需求（kW 免掉 H 组）
    if (haloG) { oTot += 2ull * htB; }
    if (oTot + 32ull > outBytes) {
        haloG = false; pSE = pStep;
        const uint64_t sq2 = (uint64_t)npA * pSE + (uint64_t)nqA * qStep;
        oTot = kW ? (sq2 + stB) : (hB + sq2 + stB);
        if (oTot + 32ull > outBytes) { return false; }
    }
    if (kW && (hB + 32ull > outBytes)) { return false; }               // o1 装不下 H 组 ⇒ 与父包同样干净回退
    uint64_t o = kW ? 0ull : hB;                 // kW：SQ 组从 o0[0) 起排；!kW：紧接父包的 H 组
    const uint64_t phOff = 40ull * 8ull * 4ull;  // H 组内偏移（相对 bH：kW = a.o1，!kW = a.o0）
    const uint64_t qhOff = phOff + histB;
'''

C_OLD = '''    __gm__ uint8_t *b0 = reinterpret_cast<__gm__ uint8_t *>(a.o0);
'''

C_NEW = '''    __gm__ uint8_t *b0 = reinterpret_cast<__gm__ uint8_t *>(a.o0);
    __gm__ uint8_t *bH = kW ? reinterpret_cast<__gm__ uint8_t *>(a.o1) : b0;   // [v2099 B] H 组所在 arena
'''

D_OLD = '''    gBB.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(b0));
    gPH.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(b0 + phOff));
    gQH.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(b0 + qhOff));
'''

D_NEW = '''    gBB.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(bH));
    gPH.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(bH + phOff));
    gQH.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(bH + qhOff));
'''

for old, new, tag in ((A_OLD, A_NEW, "A"), (B_OLD, B_NEW, "B"), (C_OLD, C_NEW, "C"), (D_OLD, D_NEW, "D")):
    assert K.count(old) == 1, "改 %s 的锚点命中 %d 次" % (tag, K.count(old))
    K = K.replace(old, new, 1)

# ------------------------------------------------------------------ host
H = io.open(PAR / "op_host/radius.cpp", encoding="utf-8", newline="").read()
H_OLD = '''        const bool csr_shaped = (SMALL_US == 0u) && (bx <= 1u) && (by <= 1u) &&
                                ((d == 2) || (d == 3)) && (num_cores_aiv == 40) &&
                                (n >= 4096) && (n <= 16777216) &&
                                (m >= 1024) && (m <= 131072) &&
                                (((k >= 32) && (k <= 2048) && ((k & 7) == 0)) ||
                                 ((dtype_x == ge::DT_FLOAT) && (d == 2) && (n <= 8192) &&
                                  (k >= 9) && (k <= 31))) &&
                                (r > 0.0f) && (r * r <= 3.402823466e38f);
'''
H_NEW = '''        // [v2099] kW（c6）档 n 下界 4096 → 1024：只有 kW 分支放宽，非 kW 分支仍要求 n >= 4096。
        const bool csr_shaped = (SMALL_US == 0u) && (bx <= 1u) && (by <= 1u) &&
                                ((d == 2) || (d == 3)) && (num_cores_aiv == 40) &&
                                (n <= 16777216) &&
                                (m >= 1024) && (m <= 131072) &&
                                (((n >= 4096) && (k >= 32) && (k <= 2048) && ((k & 7) == 0)) ||
                                 ((dtype_x == ge::DT_FLOAT) && (d == 2) && (n >= 1024) && (n <= 8192) &&
                                  (k >= 9) && (k <= 31))) &&
                                (r > 0.0f) && (r * r <= 3.402823466e38f);
'''
assert H.count(H_OLD) == 1, "host 锚点命中 %d 次" % H.count(H_OLD)
H = H.replace(H_OLD, H_NEW, 1)

# ------------------------------------------------------------------ 落盘
(PKG / "op_kernel").mkdir(parents=True, exist_ok=True)
(PKG / "op_host").mkdir(parents=True, exist_ok=True)
for name, txt in (("op_kernel/radius.cpp", K), ("op_host/radius.cpp", H)):
    with io.open(PKG / name, "w", encoding="utf-8", newline="\n") as f:
        f.write(txt)
for name in ("op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h"):
    shutil.copyfile(PAR / name, PKG / name)

print("kernel lines: %d -> %d (+%d)" % (K.count("\n") - A_OLD.count("\n") - B_OLD.count("\n") - 1,
                                        K.count("\n"), len(A_NEW.split("\n")) + len(B_NEW.split("\n"))))
print("CRLF kernel=%d host=%d" % (K.count("\r\n"), H.count("\r\n")))
tot = sum((PKG / n).stat().st_size for n in
          ("op_kernel/radius.cpp", "op_host/radius.cpp", "op_kernel/radius_tiling.h",
           "op_kernel/tiling_key_radius.h"))
print("total 4 files bytes = %d (%.1f KB)" % (tot, tot / 1024.0))
