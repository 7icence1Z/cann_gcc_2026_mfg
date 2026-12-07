# -*- coding: utf-8 -*-
"""v2155 · 机制 F1（三平面合并向量化）的**反证**门禁 —— 结论：不等价，不许发。

背景：本炮原计划把 `RadiusGlobalCSR` 里「坐标 -> 格号 cid」的三平面合并从逐点标量
升成按块向量（`Muls`+`Add` + 一次 `Cast`），省掉每点 3 次 UB 标量读 + 2 次整数乘加。
父包自己在 L4240-4242 已经写过这条不可行的判断，本脚本把它变成**可复现的算术证据**。

关键事实（读代码得出的，不是推导）：
  ① `RadiusCsrCidPlanesF`（v2155/base L3785-3810）写进三平面的是
        p = clamp((v - mn) * iv, 0, gn-1)
     —— **只有 `Adds`/`Muls`/`Maxs`/`Mins`，没有任何 `Cast`** ⇒ 平面里是**未截断的浮点**。
  ② 父包逐点算 cid 的公式（base L4260-4262）是
        cid = (int32_t)px + (int32_t)py * gx + ((int32_t)pz) * gxy
     —— **先逐平面截断**，再在整数域加权。
  ③ F1 的折叠式是  cid' = (int32_t)(px + gx*py + gxy*pz)
     —— **加权在浮点域做、只截断一次**。

`(int32)(a + b) != (int32)a + (int32)b` 只要 a/b 不是整数 ⇒ ②③ 一般不等。
本脚本用**真实形状**（c4/c5 判题口径的 gx/gy/iv 量级）随机坐标复现这个不等，并给出错格率。

第二个门（正向对照）钉住"到底差在哪一步"：
        cid'' = (int32_t)((float)(int32_t)px + (float)(int32_t)py * gx + ...)
     在"平面值 < 2^24"时与 ② **逐位相同**（整数在 fp32 里精确、和的量级 < 2^24）
     ⇒ 说明**只有"逐平面截断"这一步是必须的**，加权可以在向量域做；
     缺的不是算术，而是「把 float 平面就地截断成 int32 再做加权乘法」所需的向量原语：
     `Muls<int32_t>` **是禁项**、`Add<int32_t>` **本仓 0 处先例**、
     `Cast(int32<-float)` 可用（本臂 L4935 在用）而 `Cast(float<-int32)` 有 `v371` RE 前科
     ⇒ 真机安全性没有依据。这就是本包**不发**的原因。

用法：python -B build/v2155_f1_unit.py
"""
import io
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'research', '2dtile'))
import ab2dt as ab  # noqa: E402

PKG = 'v2155-csr-fold-vec'
OUTD = os.path.join(HERE, '_v2155')
if not os.path.isdir(OUTD):
    os.makedirs(OUTD)

BODY = r'''
// ===== v2155 机制 F1 反证 =====
static uint32_t g_rng = 20251202u;
static inline uint32_t rnd() { g_rng = g_rng * 1664525u + 1013904223u; return g_rng >> 8; }
static inline float rndf() { return (float)(int32_t)(rnd() % 1000000u) / 1000000.0f; }

// 复刻 RadiusCsrCidPlanesF 的**浮点**算式（顺序逐条一致：Adds -> Muls -> Maxs -> Mins）
static inline float plane_of(float v, float mn, float iv, int32_t gn) {
    float p = v - mn;
    p = p * iv;
    if (p < 0.0f) { p = 0.0f; }
    if (p > (float)gn - 1.0f) { p = (float)gn - 1.0f; }
    return p;
}

int main() {
    // c4 判题口径量级：n∈[16384,20480)，每核 npt≈819；c5：npt≈1433。
    //   gx/gy 由 `gg = ceil(span*iv)`、`iv = 1/max(span/G, r)` 给出 ⇒ 用几组真实比例扫。
    const int32_t GX[] = {2, 3, 4, 5, 7, 8, 11, 16, 24, 32, 40, 64, 80, 128};
    const float   RNG_MUL[] = {1.0f, 1.37f, 2.5f, 7.31f};   // span/G 与 r 的相对大小

    long long trials = 0, lanes = 0;
    long long bad_fold = 0, bad_trunc = 0;      // 折叠式错格数 / 正向对照错误数
    long long int_planes_ok = 0;                // 平面恰好是整数时的错格数（解释我第一版为什么假绿）
    int32_t worst = 0;

    for (int gi = 0; gi < (int)(sizeof(GX) / sizeof(GX[0])); ++gi) {
        for (int ri = 0; ri < (int)(sizeof(RNG_MUL) / sizeof(RNG_MUL[0])); ++ri) {
            const int32_t gx = GX[gi];
            const int32_t gy = GX[(gi * 3 + 1) % (int)(sizeof(GX) / sizeof(GX[0]))];
            const int32_t gz = 3;
            const int32_t gxy = gx * gy;
            if ((int64_t)gx * gy * gz > 1728) { continue; }
            // 格宽 = 1/iv；坐标系跨度 = (gx-1)/iv 量级 ⇒ iv = (gx-1)/span，取 RNG_MUL 扰动
            const float iv = 1.0f * RNG_MUL[ri];
            const float mn = -0.5f * rndf();
            const int32_t len = 1 + (int32_t)(rnd() % 512u);
            for (int pass = 0; pass < 2; ++pass) {   // pass 0 = 真实坐标；pass 1 = 特意落在整格点
                long long local_bad = 0;
                for (int32_t t = 0; t < len; ++t) {
                    float px, py, pz;
                    if (pass == 0) {
                        const float vx = mn + rndf() * ((float)(gx - 1) + 0.999f) / iv;
                        const float vy = mn + rndf() * ((float)(gy - 1) + 0.999f) / iv;
                        const float vz = mn + rndf() * ((float)(gz - 1) + 0.999f) / iv;
                        px = plane_of(vx, mn, iv, gx);
                        py = plane_of(vy, mn, iv, gy);
                        pz = plane_of(vz, mn, iv, gz);
                    } else {
                        // ⚠️ 这一档是**我第一版测试的形态**：直接喂整数平面。
                        //   它恰恰**不是** `RadiusCsrCidPlanesF` 的输出形态（那里没有 Cast），
                        //   所以它全绿 ⇒ 第一版 `mismatches=0` 是**自我欺骗**。保留它作为对照。
                        px = (float)(int32_t)(rnd() % (uint32_t)gx);
                        py = (float)(int32_t)(rnd() % (uint32_t)gy);
                        pz = (float)(int32_t)(rnd() % (uint32_t)gz);
                    }
                    // ② 父包标量公式（ground truth）
                    const int32_t ref = (int32_t)px + (int32_t)py * gx + (int32_t)pz * gxy;
                    // ③ F1 折叠式（浮点加权、一次截断）
                    const float foldf = px + py * (float)(int32_t)gx + pz * (float)(int32_t)gxy;
                    const int32_t fold = (int32_t)foldf;
                    // 正向对照：逐平面截断后再在浮点域加权（整数 < 2^24 ⇒ 精确）
                    const int32_t tr = (int32_t)((float)(int32_t)px + (float)(int32_t)py * (float)(int32_t)gx
                                                 + (float)(int32_t)pz * (float)(int32_t)gxy);
                    if (fold != ref) {
                        ++bad_fold;
                        ++local_bad;
                        const int32_t d = (fold > ref) ? (fold - ref) : (ref - fold);
                        if (d > worst) { worst = d; }
                    }
                    if (tr != ref) { ++bad_trunc; }
                    ++lanes;
                }
                if (pass == 0) { ++trials; }
                if (pass == 1) { int_planes_ok += local_bad; }
            }
        }
    }
    fprintf(stdout, "NEG trials=%lld lanes=%lld fold_mismatch=%lld worst_dcid=%d trunc_mismatch=%lld int_plane_mismatch=%lld\n",
            trials, lanes, bad_fold, worst, bad_trunc, int_planes_ok);
    if (bad_fold == 0) {
        fprintf(stdout, "RESULT: INCONCLUSIVE（真实坐标下没抓到错格 => 反证没成立，重审参数）\n");
        return 2;
    }
    if (bad_trunc != 0) {
        fprintf(stdout, "RESULT: FAIL（正向对照都错了 => 平台浮点核对本身有问题）\n");
        return 3;
    }
    if (int_planes_ok != 0) {
        fprintf(stdout, "RESULT: FAIL（整格点居然也能错 => 与期望不符）\n");
        return 4;
    }
    fprintf(stdout, "RESULT: F1 不等价（真实坐标 fold_mismatch=%lld/%lld；整格中心 0 错）=> 不许发\n",
            bad_fold, lanes);
    return 0;
}
'''


def main():
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    # `Cast(int32 <- float)` 这两个本地门禁补丁长在内核源里（`#if defined(FPGATE_LAND)` 块），
    # 本脚本不抽内核 ⇒ 从源文件里原样抽出来，不手抄，避免漂移。
    with io.open(os.path.join(HERE, '..', 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp'),
                 encoding='utf-8') as f:
        ksrc = f.read()
    marker = '// ===== [v2063] 本地门禁 shim 补丁'
    i = ksrc.find(marker)
    assert i >= 0, '没找到 v2063 shim 补丁块'
    j = ksrc.find('\n#endif', i)
    assert j > i, 'v2063 补丁块没有闭合 #endif'
    gate_patch = ksrc[i:j + len('\n#endif')]
    parts = [
        '// 自动生成，勿手改（build/v2155_f1_unit.py）',
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        gate_patch,
        BODY,
    ]
    tu = os.path.join(OUTD, '_tu_f1unit.cpp')
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_f1unit.exe')
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        print('编译失败:')
        print((p.stderr or '')[:3000])
        return 1
    print('编译 OK: _f1unit.exe')
    r = subprocess.run([exe], capture_output=True, text=True, encoding='utf-8', errors='replace')
    print(((r.stdout or '') + (r.stderr or '')).rstrip())
    return 0 if r.returncode == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
