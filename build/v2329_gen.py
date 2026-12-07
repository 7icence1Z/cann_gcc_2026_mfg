# -*- coding: utf-8 -*-
"""v2329-c5-slide3d 生成器：从 v2325-us4-slim（体积瘦身底座）派生。

唯一变量：`RadiusGlobalCSR` 的 `DD==3` 阶段 5 的格循环 —— 把沿最内层轴 `cx`
相邻的 `W∈{1,2,3}` 个格合并成一个"合并池"（点窗 x ∈ [cx-1, cx+W]，
池点数 = 单格池的 (W+2)/3 倍），`W` 每次现场由 `al64 <= min(pcap, nmax)` 决定。
`DD==2` 时 `wcap==1` ⇒ `W==1`，与原实现逐表达式等价。
⚠️ 合并分支**不用预处理开关**：`extract_core()` 会把函数体外的 `#define` 丢掉（本仓探针/门禁
都走 extract_core），用 `#ifdef` 会让合并分支在门禁里静默消失（v2329 第一版就踩过）。

设计理由写在 `ops/radius/v2329-c5-slide3d/NOTES.md`，这里只做文本变换。

用法：
    python -X utf8 -B build/v2329_gen.py
"""
import hashlib
import io
import os
import shutil
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2325-us4-slim')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2329-c5-slide3d')

A_FOR = '    for (int32_t c = cB; c < cE; ++c) {'
A_END = '        const int32_t al64 = (used + 63) & ~63;'

NEW = r'''    int32_t cAdv = 1;
    for (int32_t c = cB; c < cE; c += cAdv) {
        cAdv = 1;
        const int32_t cx0 = c % gx, cy0 = (c / gx) % gy, cz0 = (DD == 3) ? (c / gxy) : 0;
        int32_t nsl = 0, used = 0, real = 0, hstart = 0;
        int32_t wb = 1;
        int32_t qLo = 0, qHi = 0, qn = 0;
        const int32_t cLo0 = (int32_t)u.qOff.GetValue((uint32_t)c);
        const int32_t cHi0 = (int32_t)u.qOff.GetValue((uint32_t)(c + 1));
        qLo = (cLo0 > Q0i) ? cLo0 : Q0i;
        qHi = (cHi0 < Q1i) ? cHi0 : Q1i;
        qn = qHi - qLo;
        if (qn <= 0) { continue; }
        if (useHalo) {
            const uint32_t hp = (uint32_t)((cy0 + 1) * gxa + cx0 + 1);
            hstart = (int32_t)(u.spA.GetValue(hp) + 0.5f);
            real = (int32_t)(u.spB.GetValue(hp) + 0.5f);
            used = real;
#ifdef RADIUS_PROBE
            if (real > 0) { RadiusProbeHook(5, real); }
#endif
        } else {
            const int32_t xlo = (cx0 > 0) ? (cx0 - 1) : 0;
            const int32_t wcap = (DD == 3) ? 3 : 1;
            const int32_t xhiM = (cx0 + wcap < gx) ? (cx0 + wcap) : (gx - 1);
            const int32_t kmax = xhiM - xlo;
            int32_t cf0s[9];
            int32_t cm[9][5];
            int32_t nr = 0;
            int32_t usedC[4], realC[4];
            for (int32_t w = 0; w <= 3; ++w) { usedC[w] = 0; realC[w] = 0; }
            for (int32_t dz = -1; dz <= 1; ++dz) {
                if (DD == 2 && dz != 0) { continue; }
                const int32_t z0 = cz0 + dz;
                if (z0 < 0 || z0 >= gz) { continue; }
                for (int32_t dy = -1; dy <= 1; ++dy) {
                    const int32_t y0 = cy0 + dy;
                    if (y0 < 0 || y0 >= gy) { continue; }
                    const int32_t cf0 = xlo + y0 * gx + z0 * gxy;
                    for (int32_t k = 0; k <= 4; ++k) { cm[nr][k] = 0; }
                    int32_t acc = 0;
                    for (int32_t k = 0; k <= kmax; ++k) {
                        const int32_t c1 = u.cTot.GetValue((uint32_t)(cf0 + k));
                        if (c1 > 0) { acc += c1; }
                        cm[nr][k] = acc;
                    }
                    if (acc <= 0) { continue; }
                    cf0s[nr] = cf0;
                    ++nr;
                    for (int32_t w = 1; w <= wcap; ++w) {
                        const int32_t k2 = (w + 1 <= kmax) ? (w + 1) : kmax;
                        const int32_t rl = cm[nr - 1][k2];
                        usedC[w] += (rl + 7) & ~7;
                        realC[w] += rl;
                    }
                }
            }
            if (wcap > 1) {
                int32_t lim = (int32_t)RadiusCsrUB<DD>::pcap;
                if (lim > (int32_t)RadiusCsrUB<DD>::nmax) { lim = (int32_t)RadiusCsrUB<DD>::nmax; }
                for (int32_t w = wcap; w >= 2; --w) {
                    if (cx0 + w > gx) { continue; }
                    if (c + w > cE) { continue; }
                    if (realC[w] <= 0) { continue; }
                    if (((usedC[w] + 63) & ~63) > lim) { continue; }
                    const int32_t cLo1 = (int32_t)u.qOff.GetValue((uint32_t)(c + w));
                    const int32_t qHi1 = (cLo1 < Q1i) ? cLo1 : Q1i;
                    if (qHi1 - qLo <= 0) { continue; }
                    wb = w;
                    break;
                }
            }
            for (int32_t r = 0; r < nr; ++r) {
                const int32_t k2 = (wb + 1 <= kmax) ? (wb + 1) : kmax;
                const int32_t rl = cm[r][k2];
                if (rl <= 0) { continue; }
                sCell[nsl] = cf0s[r];
                sCnt[nsl] = rl;
                ++nsl;
            }
            used = usedC[wb];
            real = realC[wb];
            if (wb > 1) {
                const int32_t cHi1 = (int32_t)u.qOff.GetValue((uint32_t)(c + wb));
                qHi = (cHi1 < Q1i) ? cHi1 : Q1i;
                qn = qHi - qLo;
                cAdv = wb;
            }
        }
#ifdef RADIUS_PROBE
        RadiusProbeHook(11, qn);
        RadiusProbeHook(22, nsl);
        RadiusProbeHook(23, used >> 3);
#endif
        const int32_t al64 = (used + 63) & ~63;'''


def md5(b):
    return hashlib.md5(b).hexdigest()


def main():
    kp = os.path.join(SRC, 'op_kernel', 'radius.cpp')
    src = io.open(kp, encoding='utf-8', newline='').read()
    lines = src.split('\n')
    fi = [i for i, l in enumerate(lines) if l == A_FOR]
    ei = [i for i, l in enumerate(lines) if l == A_END]
    assert len(fi) == 1, 'A_FOR %d' % len(fi)
    assert len(ei) == 1, 'A_END %d' % len(ei)
    i0, i1 = fi[0], ei[0]
    assert i0 < i1 < i0 + 80, 'window %d..%d' % (i0, i1)
    body = '\n'.join(lines[i0:i1])
    assert body.count('const int32_t cx =') == 1

    new = '\n'.join(lines[:i0]) + '\n' + NEW + '\n' + '\n'.join(lines[i1 + 1:])
    assert '\r' not in new and not new.startswith('\ufeff')
    assert 'wcap' in new and new.count('int32_t wb = 1;') == 1
    nb = new.encode('utf-8')

    if os.path.isdir(DST):
        keep_notes = None
        npath = os.path.join(DST, 'NOTES.md')
        if os.path.isfile(npath):
            keep_notes = io.open(npath, encoding='utf-8', newline='').read()
        shutil.rmtree(DST)
    else:
        keep_notes = None
    shutil.copytree(SRC, DST)
    io.open(os.path.join(DST, 'op_kernel', 'radius.cpp'), 'w', encoding='utf-8', newline='\n').write(new)
    if keep_notes is not None:
        # 血统包的 NOTES.md 只是模板：本包自己的 NOTES 必须保留，否则重跑生成器会把它冲掉。
        io.open(os.path.join(DST, 'NOTES.md'), 'w', encoding='utf-8', newline='\n').write(keep_notes)
        print('NOTES.md 保留（%d B）' % len(keep_notes.encode('utf-8')))

    tot = 0
    for r, ds, fs in os.walk(DST):
        for f in fs:
            tot += os.path.getsize(os.path.join(r, f))
    print('kernel %d B (%s) -> %d B (%s)  delta %+d' % (
        len(src.encode('utf-8')), md5(src.encode('utf-8'))[:12],
        len(nb), md5(nb)[:12], len(nb) - len(src.encode('utf-8'))))
    print('package %d B' % tot)
    assert len(nb) < 390000
    return 0


if __name__ == '__main__':
    sys.exit(main())
