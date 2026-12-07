# -*- coding: utf-8 -*-
"""v2640-p1-merged: merge four ready P1 packages onto the strongest base.

Base   : ops/radius/v2605-us4-break5      (= v2597-c3vec + us4fast P1 table + P2 flag)
Apply  : v2606-c5fast   (3 code edits + 1 helper, DD==3 candidate-domain right-sizing)
Apply  : v2609-c3fast   (host/kernel m gate 512->128 + r<=0.75h fail-closed guard)
Apply  : v2599-c4cellub (self-contained UB 2D tile + 1-ring halo arm, 401-line snippet)

Outputs (both deterministic rebuilds from the base):
  devlab_tmp/v2640-p1-merged.prestrip/   comments intact (run comment-anchored probes here)
  devlab_tmp/v2640-p1-merged/            4 upload files, comments stripped line-preserving
                                          (line numbers preserved; CORE-* markers kept)

Only op_kernel/radius.cpp is edited for c5fast/c3vec/c4cell; op_host/radius.cpp gets the
v2609 gate edit; tiling headers are copied unchanged.
"""
import hashlib
import io
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2605-us4-break5')
PRESTRIP = os.path.join(ROOT, 'devlab_tmp', 'v2640-p1-merged.prestrip')
DST = os.path.join(ROOT, 'devlab_tmp', 'v2640-p1-merged')
SNIP = os.path.join(ROOT, 'build', 'c4cellub', 'snippet_ub2d.hpp')

FILES4 = ['op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
          'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']


def md5(path):
    return hashlib.md5(open(path, 'rb').read()).hexdigest()


def rep(text, old, new, tag):
    n = text.count(old)
    if n != 1:
        raise SystemExit('FATAL anchor %s hit %d (expect 1)' % (tag, n))
    print('  patch %-10s %+6d B' % (tag, len(new.encode('utf-8')) - len(old.encode('utf-8'))))
    return text.replace(old, new, 1)


def strip_line(line, state):
    """Line-preserving comment stripper (same semantics as build/c4cellub/mkpkg.py)."""
    out = []
    i, L = 0, len(line)
    st = state[0]
    while i < L:
        c = line[i]
        if st == 'block':
            if c == '*' and i + 1 < L and line[i + 1] == '/':
                st = 'code'
                i += 2
            else:
                i += 1
            continue
        if st in ('str', 'chr'):
            q = '"' if st == 'str' else "'"
            out.append(c)
            if c == '\\' and i + 1 < L:
                out.append(line[i + 1])
                i += 2
                continue
            if c == q:
                st = 'code'
            i += 1
            continue
        if c == '/' and i + 1 < L and line[i + 1] == '/':
            if 'CORE-' in line[i:]:          # hostsim extraction markers must survive
                out.append(line[i:])
            break
        if c == '/' and i + 1 < L and line[i + 1] == '*':
            st = 'block'
            i += 2
            continue
        if c == '"':
            st = 'str'
            out.append(c)
            i += 1
            continue
        if c == "'":
            st = 'chr'
            out.append(c)
            i += 1
            continue
        out.append(c)
        i += 1
    state[0] = st
    return ''.join(out).rstrip()


# ---------------------------------------------------------------------------
# 1) copy base -> prestrip
# ---------------------------------------------------------------------------
for d in (PRESTRIP, DST):
    if os.path.isdir(d):
        shutil.rmtree(d)
shutil.copytree(SRC, PRESTRIP)
print('base copied: %s' % SRC)

K = os.path.join(PRESTRIP, 'op_kernel', 'radius.cpp')
s = io.open(K, encoding='utf-8', newline='').read()
assert '\r' not in s, 'base kernel has CR'

# ---------------------------------------------------------------------------
# 2) v2606-c5fast (D==3 candidate-domain right-sizing)
# ---------------------------------------------------------------------------
print('[v2606-c5fast]')
s = rep(s, """            for (int32_t ci = 0; ci < 2; ++ci) {
                const int32_t cp = (ci == 0) ? 1728 : 1000;""",
        """            for (int32_t ci = 0; ci < 2; ++ci) {
                // [v2606 COARSE] first try the coarse 10/1000 grid (old 12/1728 kept as fallback)
                const int32_t cp = (ci == 0) ? 1000 : 1728;""", 'C-grid')

s = rep(s,
        """            bool spOK = useHalo ? true : ((qn >= 2) && (real >= 64) && (al64 <= (int32_t)RadiusCsrUB<DD>::nmax));""",
        """            bool spOK = useHalo ? true : ((qn >= 2) && (real >= ((DD == 3) ? 16 : 64)) && (al64 <= (int32_t)RadiusCsrUB<DD>::nmax));""",
        'D-spok')

s = rep(s, """        //   ===== [v2117 M1 -> v2120] 邻域按行合并成连续 run：DD=2 每格 9→3 run，DD=3 每格 27→9 run =====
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
                const int32_t xhi = (cx + cd[1] < gx) ? (cx + cd[1]) : (gx - 1);""", 'A-main')

s = rep(s, """                            int32_t pfc[27]; int32_t pfn[27];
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
                                    const int32_t xhi = (nx + cd2[1] < gx) ? (nx + cd2[1]) : (gx - 1);""", 'B-pref')

HELP = """// [v2606 CANDCUT] per-axis neighborhood intersection cut (DD!=3 keeps +-1). Compare coordinates
//   directly against this cell's low/high bounds; <= / >= only ever keep extra cells, never fewer.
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
s = rep(s, """#define RPAD(off, len) do {} while (0)
#endif

template <int DD, bool FP16, class SyncFn>""",
        """#define RPAD(off, len) do {} while (0)
#endif

""" + HELP + """template <int DD, bool FP16, class SyncFn>""", 'E-help')

# ---------------------------------------------------------------------------
# 3) v2609-c3fast (CSR m gate 128 + r<=0.75h fail-closed guard)
# ---------------------------------------------------------------------------
print('[v2609-c3fast]')
s = rep(s, '    if (a.m < (kW ? (int64_t)1024 : (int64_t)512)) { return false; }',
        '    if (a.m < (kW ? (int64_t)1024 : (int64_t)128)) { return false; }', 'M-gate')
s = rep(s, """    if (DD == 2) { gn[2] = 1; cs[2] = 1.0f; iv[2] = 1.0f; }   // 只在 D=2 时占位，D=3 保留真网格
    PipeBarrier<PIPE_ALL>();
    syncAll();                                    // #1b
    if (bad) { return false; }                    // 退化网格：40 核一致回退
""",
        """    if (DD == 2) { gn[2] = 1; cs[2] = 1.0f; iv[2] = 1.0f; }   // 只在 D=2 时占位，D=3 保留真网格
    // [v2609] 3x3 pool safety guard: ball must fit the 3x3 cell box <=> r <= 0.75*cs[d]
    bool rSafe = true;
    for (int32_t d = 0; d < DD; ++d) { if (!(a.r <= 0.75f * cs[d])) { rSafe = false; } }
    PipeBarrier<PIPE_ALL>();
    syncAll();                                    // #1b
    if (bad || !rSafe) { return false; }          // degenerate grid / r too large: 40-core fallback
""", 'rguard')

# host gate
H = os.path.join(PRESTRIP, 'op_host', 'radius.cpp')
h = io.open(H, encoding='utf-8', newline='').read()
assert '\r' not in h
h = rep(h, '(m >= (kW_h ? 1024 : 512)) && (m <= 131072) &&',
        '(m >= (kW_h ? 1024 : 128)) && (m <= 131072) &&', 'H-gate')
io.open(H, 'w', encoding='utf-8', newline='\n').write(h)

# ---------------------------------------------------------------------------
# 4) v2599-c4cellub arm (snippet + one dispatch line)
# ---------------------------------------------------------------------------
print('[v2599-c4cellub]')
snip = io.open(SNIP, encoding='utf-8', newline='').read().rstrip('\n')
assert '\r' not in snip
lines = s.split('\n')
anchor = None
for i, ln in enumerate(lines):
    if ln.startswith('struct RadiusCellUB {'):
        anchor = i
        break
if anchor is None:
    raise SystemExit('FATAL RadiusCellUB anchor not found')
lines[anchor:anchor] = snip.split('\n') + ['']

hook = None
for i, ln in enumerate(lines):
    if 'if (RadiusGlobalCSR<2, false>(args_, DevSyncAll{})) { return; }' in ln:
        hook = i
        break
if hook is None:
    raise SystemExit('FATAL CSR<2> dispatch line not found')
indent = lines[hook][:len(lines[hook]) - len(lines[hook].lstrip())]
lines[hook:hook] = [indent + 'if (RadiusCub2DOn && RadiusCellUB2D<2, false>(args_)) { return; }']
s = '\n'.join(lines)
print('  arm snippet inserted: +%d B' % len(snip.encode('utf-8')))

io.open(K, 'w', encoding='utf-8', newline='\n').write(s)
print('prestrip kernel written: %d B / %d lines' % (len(s.encode('utf-8')), len(lines)))

# ---------------------------------------------------------------------------
# 5) build upload dir; strip kernel comments to fit < 386 000 B (4 files)
# ---------------------------------------------------------------------------
shutil.copytree(PRESTRIP, DST)
# replace kernel with stripped version (line-preserving)
state = ['code']
out = [strip_line(l, state) for l in s.split('\n')]
assert state[0] == 'code', 'unclosed block comment/string'
stripped = '\n'.join(out)
io.open(os.path.join(DST, 'op_kernel', 'radius.cpp'), 'w', encoding='utf-8', newline='\n').write(stripped)
print('kernel strip: %d -> %d B (saved %d)' % (len(s.encode('utf-8')), len(stripped.encode('utf-8')),
                                              len(s.encode('utf-8')) - len(stripped.encode('utf-8'))))

# ---------------------------------------------------------------------------
# 6) checks
# ---------------------------------------------------------------------------
print('\n== upload 4 files ==')
tot = 0
for rel in FILES4:
    p = os.path.join(DST, rel)
    b = open(p, 'rb').read()
    tot += len(b)
    print('%-34s %8d B  CRLF=%d  CR=%d  BOM=%s  md5=%s' %
          (rel, len(b), b.count(b'\r\n'), b.count(b'\r'), b[:3] == b'\xef\xbb\xbf', md5(p)))
print('TOTAL 4 files = %d B  (limit 386000, headroom %d; 390 KiB=%d)' %
      (tot, 386000 - tot, 390 * 1024))
assert tot < 386000, 'over 386000 B budget'

print('\n== static red lines ==')
for rel in FILES4:
    t = io.open(os.path.join(DST, rel), encoding='utf-8', newline='').read()
    bad = []
    for tok in ('PRINTF', 'getenv'):
        if tok in t:
            bad.append(tok)
    if bad:
        raise SystemExit('%s contains %s' % (rel, bad))
print('PRINTF/getenv: none')
hh = io.open(os.path.join(DST, 'op_host', 'radius.cpp'), encoding='utf-8', newline='').read()
print('workspace[0]=0 occurrences:', hh.count('GetWorkspaceSizes(1)[0] = 0'), '/',
      hh.count('currentWorkspace[0] = 0'))
print('unsigned->float raw cast candidates:',
      [ln.strip()[:90] for ln in io.open(os.path.join(DST, 'op_kernel/radius.cpp'),
                                         encoding='utf-8').read().split('\n')
       if '(float)(' in ln and 'uint' in ln])

print('\nDONE')
