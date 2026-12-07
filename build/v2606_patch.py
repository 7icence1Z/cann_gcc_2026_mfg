# -*- coding: utf-8 -*-
# [v2606-c5fast] 从 v2597-c3vec 派生：两处改动（候选域右尺寸，仅 DD==3 生效）
#   ① 网格 12/1728 -> 10/1000（先取粗档，旧档仍作回落）
#   ② 邻域逐轴求交裁剪：27 格 -> 与查询盒真正相交的格
import io, os, shutil, hashlib, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2597-c3vec')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2606-c5fast')
K = os.path.join(DST, 'op_kernel', 'radius.cpp')

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)

s = io.open(K, encoding='utf-8', newline='').read()
ACC = [0]


def rep(old, new, tag):
    global s
    n = s.count(old)
    if n != 1:
        print('FATAL anchor %s hit %d' % (tag, n))
        sys.exit(1)
    s = s.replace(old, new, 1)
    d = len(new.encode('utf-8')) - len(old.encode('utf-8'))
    ACC[0] += d
    print('ok %-8s %+6d B' % (tag, d))


# ---------- ① 网格：DD==3 先取粗网格 ----------
rep(
"""            for (int32_t ci = 0; ci < 2; ++ci) {
                const int32_t cp = (ci == 0) ? 1728 : 1000;""",
"""            for (int32_t ci = 0; ci < 2; ++ci) {
                // [v2606 COARSE] 先取粗网格 10/1000（旧 12/1728 留作回落）
                const int32_t cp = (ci == 0) ? 1000 : 1728;""",
'C-grid')

# ---------- ② spOK 的 real 门：粗格+裁剪后池面变小（仅 DD==3） ----------
rep(
"""            bool spOK = useHalo ? true : ((qn >= 2) && (real >= 64) && (al64 <= (int32_t)RadiusCsrUB<DD>::nmax));""",
"""            bool spOK = useHalo ? true : ((qn >= 2) && (real >= ((DD == 3) ? 16 : 64)) && (al64 <= (int32_t)RadiusCsrUB<DD>::nmax));""",
'D-spok')

# ---------- ③ 主邻域枚举：逐轴求交 ----------
rep(
"""        //   ===== [v2117 M1 -> v2120] 邻域按行合并成连续 run：DD=2 每格 9→3 run，DD=3 每格 27→9 run =====
        for (int32_t dz = -1; dz <= 1; ++dz) {
            if (DD == 2 && dz != 0) { continue; }
            const int32_t z0 = cz + dz;
            if (z0 < 0 || z0 >= gz) { continue; }
            for (int32_t dy = -1; dy <= 1; ++dy) {
                const int32_t y0 = cy + dy;
                if (y0 < 0 || y0 >= gy) { continue; }
                const int32_t xlo = (cx > 0) ? (cx - 1) : 0;
                const int32_t xhi = (cx + 1 < gx) ? (cx + 1) : (gx - 1);""",
"""        //   ===== [v2117 M1 -> v2120] 邻域按行合并成连续 run：DD=2 每格 9→3 run，DD=3 每格 27→9 run =====
        int32_t cd[6];
        RadiusCsrCut<DD>(u, padF, gQX, gQY, gQZ, gmn, cs, cx, cy, cz, a.r, qn, qLo, cd);
        for (int32_t dz = cd[4]; dz <= cd[5]; ++dz) {
            if (DD == 2 && dz != 0) { continue; }
            const int32_t z0 = cz + dz;
            if (z0 < 0 || z0 >= gz) { continue; }
            for (int32_t dy = cd[2]; dy <= cd[3]; ++dy) {
                const int32_t y0 = cy + dy;
                if (y0 < 0 || y0 >= gy) { continue; }
                const int32_t xlo = (cx + cd[0] > 0) ? (cx + cd[0]) : 0;
                const int32_t xhi = (cx + cd[1] < gx) ? (cx + cd[1]) : (gx - 1);""",
'A-main')

# ---------- ④ 预取枚举：同一套裁剪（保证与主路逐格一致） ----------
rep(
"""                            int32_t pfc[27]; int32_t pfn[27];
                            int32_t pnsl = 0, pused = 0, preal = 0;
                            for (int32_t dz = -1; dz <= 1; ++dz) {
                                if (DD == 2 && dz != 0) { continue; }
                                const int32_t z0 = nz + dz;
                                if (z0 < 0 || z0 >= gz) { continue; }
                                for (int32_t dy = -1; dy <= 1; ++dy) {
                                    const int32_t y0 = ny + dy;
                                    if (y0 < 0 || y0 >= gy) { continue; }
                                    const int32_t xlo = (nx > 0) ? (nx - 1) : 0;
                                    const int32_t xhi = (nx + 1 < gx) ? (nx + 1) : (gx - 1);""",
"""                            int32_t pfc[27]; int32_t pfn[27];
                            int32_t pnsl = 0, pused = 0, preal = 0;
                            int32_t cd2[6];
                            RadiusCsrCut<DD>(u, padF, gQX, gQY, gQZ, gmn, cs, nx, ny, nz, a.r, nqn, nLo, cd2);
                            for (int32_t dz = cd2[4]; dz <= cd2[5]; ++dz) {
                                if (DD == 2 && dz != 0) { continue; }
                                const int32_t z0 = nz + dz;
                                if (z0 < 0 || z0 >= gz) { continue; }
                                for (int32_t dy = cd2[2]; dy <= cd2[3]; ++dy) {
                                    const int32_t y0 = ny + dy;
                                    if (y0 < 0 || y0 >= gy) { continue; }
                                    const int32_t xlo = (nx + cd2[0] > 0) ? (nx + cd2[0]) : 0;
                                    const int32_t xhi = (nx + cd2[1] < gx) ? (nx + cd2[1]) : (gx - 1);""",
'B-pref')

# ---------- ⑤ 新增裁剪子程序 ----------
HELP = """// [v2606 CANDCUT] 邻域逐轴求交裁剪（DD!=3 原样 ±1）。盒边与本格上/下界**直接比坐标**，
//   除掉 cs 就只剩 1 ulp 的边界误差（`<=`/`>=` 使误差只多留格，绝不少留）。
template <int DD>
__aicore__ inline void RadiusCsrCut(RadiusCsrUB<DD> &u, const DataCopyPadExtParams<float> &pf,
                                    const GlobalTensor<float> &qx, const GlobalTensor<float> &qy,
                                    const GlobalTensor<float> &qz, const float *mn, const float *cs,
                                    int32_t cx, int32_t cy, int32_t cz, float rr,
                                    int32_t qn, int32_t qLo, int32_t c[6]) {
    c[0] = -1; c[1] = 1; c[2] = -1; c[3] = 1; c[4] = -1; c[5] = 1;
    if (DD != 3) { return; }
    const int32_t QB = (int32_t)RadiusCsrUB<DD>::qblk;
    if (!(rr > 0.0f) || qn <= 0 || qn > QB) { return; }
    LocalTensor<float> qc = u.row32.template ReinterpretCast<float>();
    const uint32_t qb = (uint32_t)(qn * 4);
    DataCopyPad(qc[0], qx[(uint32_t)qLo], {1u, qb, 0u, 0u, 0u}, pf);
    DataCopyPad(qc[QB], qy[(uint32_t)qLo], {1u, qb, 0u, 0u, 0u}, pf);
    DataCopyPad(qc[2 * QB], qz[(uint32_t)qLo], {1u, qb, 0u, 0u, 0u}, pf);
    PipeBarrier<PIPE_ALL>();
    const float fx = mn[0] + (float)cx * cs[0];
    const float fy = mn[1] + (float)cy * cs[1];
    const float fz = mn[2] + (float)cz * cs[2];
    int32_t lx = 0, hx = 0, ly = 0, hy = 0, lz = 0, hz = 0;
    for (int32_t i = 0; i < qn; ++i) {
        const float x0 = qc.GetValue((uint32_t)i);
        const float y0 = qc.GetValue((uint32_t)(QB + i));
        const float z0 = qc.GetValue((uint32_t)(2 * QB + i));
        if (x0 - rr <= fx) { lx = 1; }
        if (x0 + rr >= fx + cs[0]) { hx = 1; }
        if (y0 - rr <= fy) { ly = 1; }
        if (y0 + rr >= fy + cs[1]) { hy = 1; }
        if (z0 - rr <= fz) { lz = 1; }
        if (z0 + rr >= fz + cs[2]) { hz = 1; }
    }
    c[0] = -lx; c[1] = hx; c[2] = -ly; c[3] = hy; c[4] = -lz; c[5] = hz;
}

"""
rep(
"""#define RPAD(off, len) do {} while (0)
#endif

template <int DD, bool FP16, class SyncFn>""",
"""#define RPAD(off, len) do {} while (0)
#endif

""" + HELP + """template <int DD, bool FP16, class SyncFn>""",
'E-help')

io.open(K, 'w', encoding='utf-8', newline='\n').write(s)
print('total delta %+d B' % ACC[0])
print('written %s' % K)

# ---- 体检：LF only / no BOM / 4-file byte budget ----
tot = 0
for rel in ['NOTES.md', 'op_host/radius.cpp', 'op_kernel/radius.cpp',
            'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']:
    p = os.path.join(DST, rel)
    b = open(p, 'rb').read()
    if rel != 'NOTES.md':
        tot += len(b)
    print('%-32s %8d B  CRLF=%d  BOM=%s' % (rel, len(b), b.count(b'\r\n'),
                                            b[:3] == b'\xef\xbb\xbf'))
print('upload4 = %d B (limit 386000, headroom %d)' % (tot, 386000 - tot))
print('md5 kernel = %s' % hashlib.md5(open(K, 'rb').read()).hexdigest())
