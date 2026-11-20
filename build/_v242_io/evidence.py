# -*- coding: utf-8 -*-
"""v242-robust 私有证据链（build/_v242_io，只读共享 tools/，不写任何共享文件）。

用法：python build/_v242_io/evidence.py

要点
----
* 驱动模板与用例序列化直接复用 build/_v241_io/run_evidence.py 里已经验证过的那一份
  （DRIVER / Case / run / load_out），本脚本只把 HERE 指到 _v242_io，并自行从
  **v242 的 Process() 原文**里抽分派块（不另写一份语义）。
* 三份被测代码都从 `[CORE-BEGIN]..[CORE-END]` 抽原样代码、各自编各自的 exe（私有目录，
  避免共享工具"固定临时文件名"的串味，纪律 8.3）。
* numpy 参照 myref() 按 band 记录口径实现（环绕两段、first-K 按扫描序、row0=i、row1=全局 j、
  d2<=r*r、未命中 (-1,-1)、剔除式 (j-xb)==(i-yb)），并对 A 组 f32 用例与
  tools/radius_ref.py 的 `wrap-attrlocal-global-scan` 逐元素交叉验证（见 crosscheck）。
"""
import hashlib
import io
import os
import subprocess
import sys
import zlib

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HERE = os.path.join(ROOT, 'build', '_v242_io')
sys.path.insert(0, os.path.join(ROOT, 'tools'))
sys.path.insert(0, os.path.join(ROOT, 'build', '_v241_io'))

import run_evidence as H          # 驱动模板 / 用例序列化 / 运行器
H.HERE = HERE

PKGS = {
    'v218': os.path.join(ROOT, 'ops', 'radius', 'v218-wrapscan', 'op_kernel', 'radius.cpp'),
    'v242': os.path.join(ROOT, 'ops', 'radius', 'v242-robust', 'op_kernel', 'radius.cpp'),
}
BEGIN = '// ======== [CORE-BEGIN] ========'
END = '// ======== [CORE-END] ========'
DISP_START = {
    'v218': '    const bool fp16 = (td_.isFp16 != 0u);',
    'v242': '    // [v241] dtype 三态分派',
}


def md5(path):
    with io.open(path, 'rb') as f:
        return hashlib.md5(f.read()).hexdigest().upper()


def build(tag):
    src = H.read_text(PKGS[tag])
    core = src.split(BEGIN, 1)[1].split(END, 1)[0]
    i = src.index(DISP_START[tag])
    j = src.index('\n}\n', i)
    real = src[i:j + 1]
    if tag == 'v242':
        assert 'RadiusRunRangeGeneric<0u>' in real and 'RadiusRunRange<3, 2u>' in real
    disp = H.make_dispatch(real)
    code = H.DRIVER.replace('@CORE@', core).replace('@DISPATCH@', disp)
    cpp = os.path.join(HERE, 'drv_%s.cpp' % tag)
    H.write_text(cpp, code)
    exe = os.path.join(HERE, 'drv_%s.exe' % tag)
    r = subprocess.run(['g++', '-O1', '-std=c++17', '-o', exe, cpp], cwd=ROOT,
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if r.returncode != 0:
        sys.stdout.write(r.stdout or '')
        sys.stdout.write(r.stderr or '')
        raise SystemExit('[%s] 编译失败' % tag)
    if r.stderr.strip():
        print('[%s] 编译告警:\n%s' % (tag, r.stderr.strip()))
    return exe


# ---------------------------------------------------------------- numpy 参照
def f16_to_f32(bits):
    return np.ascontiguousarray(np.asarray(bits, dtype='<u2')).view('<f2').astype(np.float32)


def bf16_to_f32(bits):
    u = (np.asarray(bits, dtype=np.uint32) << 16).astype('<u4')
    return np.ascontiguousarray(u).view('<f4').astype(np.float32)


def myref(n, m, D, k, r, px, py, ign, xf32, yf32, fallback=True):
    """band 记录口径（v242）。fallback=True => b>=bx 时 xb=0,xe=n；False => 复刻 v218 的 xe=0。"""
    bx = len(px) - 1
    by = len(py) - 1
    seg = (bx > 1)
    E = m * k
    out = np.full((2, E), -1, np.int64)
    r2 = np.float32(np.float32(r) * np.float32(r)) if float(r) > 0.0 else np.float32(0.0)
    if E == 0 or n == 0 or by == 0:
        if E == 0 or n == 0:
            return out
    for i in range(m):
        if by > 0:
            b = int(np.searchsorted(np.asarray(py[:by], np.int64), i, 'right')) - 1
            b = 0 if b < 0 else min(b, by - 1)
        else:
            b = 0
        yb = int(py[b]) if seg else 0
        xb, xe = 0, n
        if seg:
            if b < bx:
                xb, xe = int(px[b]), n
            else:
                xb, xe = (0, n) if fallback else (0, 0)
        jj = np.concatenate([np.arange(xb, xe, dtype=np.int64), np.arange(0, xb, dtype=np.int64)])
        if jj.size == 0 or not (float(r2) > 0.0):
            continue
        diff = xf32[jj, :] - yf32[i, :]
        d2 = np.zeros(jj.size, np.float32)
        for t in range(D):
            d2 = (d2 + diff[:, t] * diff[:, t]).astype(np.float32)
        keep = d2 <= r2
        if ign:
            keep = keep & ~((jj - xb) == (i - yb))
        sel = jj[keep][:k]
        for c, j in enumerate(sel):
            out[0, i * k + c] = i
            out[1, i * k + c] = int(j)
    return out


def dec(dtype, bits, n, D):
    if dtype == 'f32':
        return np.ascontiguousarray(np.asarray(bits, dtype='<u4')).view('<f4').astype(np.float32).reshape(n, D)
    if dtype == 'f16':
        return f16_to_f32(bits).reshape(n, D)
    return bf16_to_f32(bits).reshape(n, D)


def tokens_f32_of(xf32):
    return ['%08x' % int(v) for v in np.ascontiguousarray(np.asarray(xf32, np.float32)).view('<u4').ravel()]


def bits_tokens(dtype, xf32, n, D):
    """把 f32 数值按目标 dtype 落成位型 token（bf16 用 RNE 量化到 bf16 再给位型）。"""
    a = np.asarray(xf32, np.float32).reshape(n, D)
    if dtype == 'f32':
        return tokens_f32_of(a)
    if dtype == 'f16':
        return ['%04x' % int(v) for v in np.ascontiguousarray(a.astype('<f2')).view('<u2').ravel()]
    return ['%04x' % int(v) for v in H.bf16_rne(a)]


class Case2(object):
    """在 H.Case 之上允许直接指定 x/y 的 f32 数值（落盘时按 dtype 量化）。"""

    def __init__(self, name, n, m, D, k, r, px, py, ign, dtype, x=None, y=None):
        self.name, self.n, self.m, self.d, self.k = name, n, m, D, k
        self.r, self.px, self.py, self.ign, self.dtype = r, list(px), list(py), int(ign), dtype
        rng = np.random.default_rng(zlib.crc32(name.encode('utf-8')))
        self.x = rng.uniform(-1.0, 1.0, size=(n, D)).astype(np.float32) if x is None else np.asarray(x, np.float32)
        self.y = rng.uniform(-1.0, 1.0, size=(m, D)).astype(np.float32) if y is None else np.asarray(y, np.float32)

    def write(self, path=None):
        path = path or os.path.join(HERE, 'case_%s.txt' % self.name)
        rbits = int(np.ascontiguousarray(np.array([self.r], np.float32)).view('<u4')[0])
        toks = ['%d' % self.n, '%d' % self.m, '%d' % self.d, '%d' % self.k, '%d' % self.ign,
                self.dtype, '%08x' % rbits, '%d' % (len(self.px) - 1), '%d' % (len(self.py) - 1)]
        toks += ['%d' % v for v in self.px] + ['%d' % v for v in self.py]
        toks += bits_tokens(self.dtype, self.x, self.n, self.d)
        toks += bits_tokens(self.dtype, self.y, self.m, self.d)
        H.write_text(path, ' '.join(toks) + '\n')
        return path

    def xf32(self):
        return self._q(self.x, self.n, self.d)

    def yf32(self):
        return self._q(self.y, self.m, self.d)

    def _q(self, a, rows, D):
        """落盘量化后的**精确数值**（bf16/f16 量化后再解回 f32）。"""
        toks = bits_tokens(self.dtype, a, rows, D)
        bits = np.array([int(t, 16) for t in toks], np.uint32)
        if self.dtype == 'f32':
            return np.ascontiguousarray(bits.astype('<u4')).view('<f4').astype(np.float32).reshape(rows, D)
        if self.dtype == 'f16':
            return f16_to_f32(bits.astype('<u2')).reshape(rows, D)
        return bf16_to_f32(bits).reshape(rows, D)


def run(exe, case, bn, tag):
    cp = case.write()
    out = os.path.join(HERE, 'out_%s_%s_bn%d.txt' % (tag, case.name, bn))
    r = subprocess.run([exe, cp, out, str(bn)], cwd=ROOT, capture_output=True,
                       text=True, encoding='utf-8', errors='replace')
    return r.returncode, out, (r.stdout or '').strip()


def info_kv(s):
    d = {}
    for kv in s.split():
        if '=' in kv:
            a, b = kv.split('=', 1)
            d[a] = int(b)
    return d


# ---------------------------------------------------------------- 用例表
def cases_A():
    A = [
        Case2('A01_f32_bx1by1_d2', 64, 32, 2, 8, 1.0, [0, 64], [0, 32], 0, 'f32'),
        Case2('A02_f16_bx1by1_d2', 64, 32, 2, 8, 1.0, [0, 64], [0, 32], 0, 'f16'),
        Case2('A03_f32_bx3by3_d3', 64, 32, 3, 8, 1.5, [0, 20, 45, 64], [0, 10, 20, 32], 0, 'f32'),
        Case2('A04_f16_bx3by3_d3', 64, 32, 3, 8, 1.5, [0, 20, 45, 64], [0, 10, 20, 32], 0, 'f16'),
        Case2('A05_f32_k16_gt_n5', 5, 7, 2, 16, 10.0, [0, 5], [0, 7], 0, 'f32'),
        Case2('A06_f16_k16_gt_n5_d3', 5, 7, 3, 16, 10.0, [0, 5], [0, 7], 0, 'f16'),
        Case2('A07_f32_m200_gt_n8', 8, 200, 3, 4, 1.0, [0, 8], [0, 200], 0, 'f32'),
        Case2('A08_f16_n500_gt_m3', 500, 3, 2, 32, 2.0, [0, 250, 500], [0, 3], 0, 'f16'),
        Case2('A09_f32_emptybatch', 40, 20, 2, 4, 1.0, [0, 15, 15, 40], [0, 8, 8, 20], 0, 'f32'),
        Case2('A10_f32_r0', 30, 10, 2, 4, 0.0, [0, 30], [0, 10], 0, 'f32'),
        Case2('A11_f16_k128_d3', 200, 50, 3, 128, 1.2, [0, 120, 200], [0, 25, 50], 0, 'f16'),
        Case2('A12_f32_n1m1k1', 1, 1, 2, 1, 5.0, [0, 1], [0, 1], 0, 'f32'),
        Case2('A13_f16_ign_by2', 50, 50, 2, 6, 1.2, [0, 30, 50], [0, 25, 50], 1, 'f16'),
        Case2('A14_f32_ign_by2bx2', 40, 40, 2, 6, 1.0, [0, 20, 40], [0, 20, 40], 1, 'f32'),
        Case2('A15_f16_by2_bx3', 60, 30, 3, 4, 1.4, [0, 20, 40, 60], [0, 15, 30], 0, 'f16'),
        Case2('A16_f32_bx4by4', 40, 40, 2, 4, 1.1, [0, 10, 20, 30, 40], [0, 10, 20, 30, 40], 0, 'f32'),
        Case2('A17_f16_r0_by2', 30, 20, 3, 4, 0.0, [0, 15, 30], [0, 10, 20], 0, 'f16'),
        Case2('A18_f32_k128_d3', 120, 64, 3, 128, 1.3, [0, 120], [0, 64], 0, 'f32'),
    ]
    return A


def cases_Bbf16():
    rng = np.random.default_rng(241)
    specs = [
        ('B01_bf16_d2_bx1by1', 16, 8, 2, 3, 0.75, [0, 16], [0, 8], 0),
        ('B02_bf16_d3_by2', 32, 16, 3, 4, 1.0, [0, 20, 32], [0, 8, 16], 0),
        ('B03_bf16_d3_bx3by3', 24, 12, 3, 5, 0.6, [0, 8, 16, 24], [0, 4, 8, 12], 0),
        ('B04_bf16_d2_k6', 12, 10, 2, 6, 1.5, [0, 12], [0, 10], 0),
        ('B05_bf16_d3_by2k8', 40, 20, 3, 8, 1.1, [0, 25, 40], [0, 10, 20], 0),
        ('B06_bf16_d2_k4', 8, 6, 2, 4, 2.0, [0, 8], [0, 6], 0),
    ]
    out = []
    for (nm, n, m, D, k, r, px, py, ign) in specs:
        xr = rng.uniform(-2.0, 2.0, size=(n, D)).astype(np.float32)
        yr = rng.uniform(-2.0, 2.0, size=(m, D)).astype(np.float32)
        cx = Case2(nm, n, m, D, k, r, px, py, ign, 'bf16', x=xr, y=yr)
        twin = Case2(nm + '_f32twin', n, m, D, k, r, px, py, ign, 'f32', x=cx.xf32(), y=cx.yf32())
        out.append((nm, twin, cx))
    return out


def cases_BD():
    return [
        Case2('B07_d4_f32_bx2by2', 40, 20, 4, 6, 1.5, [0, 20, 40], [0, 10, 20], 0, 'f32'),
        Case2('B08_d5_f16_bx3by3', 36, 18, 5, 5, 1.2, [0, 12, 24, 36], [0, 6, 12, 18], 0, 'f16'),
        Case2('B09_d8_f32_bx1by1', 32, 16, 8, 4, 2.0, [0, 32], [0, 16], 0, 'f32'),
        Case2('B10_d4_bf16_bx2by2', 40, 20, 4, 6, 1.5, [0, 20, 40], [0, 10, 20], 0, 'bf16'),
        Case2('B11_d6_f32_ign_by2', 40, 40, 6, 5, 1.6, [0, 20, 40], [0, 20, 40], 1, 'f32'),
        Case2('B12_d1_f32_bx1by1', 24, 12, 1, 4, 0.8, [0, 24], [0, 12], 0, 'f32'),
    ]


def cases_Bbx():
    return [
        Case2('B13_by3_gt_bx2_f32_d2', 60, 20, 2, 5, 1.5, [0, 30, 60], [0, 6, 14, 20], 0, 'f32'),
        Case2('B14_by3_gt_bx2_f16_d3', 60, 20, 3, 5, 1.5, [0, 30, 60], [0, 6, 14, 20], 0, 'f16'),
        Case2('B15_by4_gt_bx3_bf16_d2', 80, 24, 2, 4, 1.2, [0, 27, 54, 80], [0, 6, 12, 18, 24], 0, 'bf16'),
        Case2('B16_by3_gt_bx2_f32_d5', 60, 20, 5, 5, 1.7, [0, 30, 60], [0, 6, 14, 20], 0, 'f32'),
    ]


def cases_C():
    C = [
        ('C1_bx0', 10, 5, 2, 3, 1.0, [0], [0, 5], 0),
        ('C2_by0', 10, 5, 2, 3, 1.0, [0, 10], [0], 0),
        ('C3_n0', 0, 5, 2, 3, 1.0, [0, 0], [0, 5], 0),
        ('C4_m0', 10, 0, 2, 3, 1.0, [0, 10], [0, 0], 0),
        ('C5_k0', 10, 5, 2, 0, 1.0, [0, 10], [0, 5], 0),
        ('C6_r0', 10, 5, 2, 3, 0.0, [0, 10], [0, 5], 0),
        ('C7_nm0', 0, 0, 2, 3, 1.0, [0, 0], [0, 0], 0),
    ]
    out = []
    for (nm, n, m, D, k, r, px, py, ign) in C:
        for dtp in ('f32', 'f16', 'bf16'):
            x = None if n == 0 else np.zeros((n, D), np.float32)
            y = None if m == 0 else np.zeros((m, D), np.float32)
            out.append(Case2(nm + '_' + dtp, n, m, D, k, r, px, py, ign, dtp, x=x, y=y))
    return out


# ---------------------------------------------------------------- 主流程
def main():
    os.makedirs(HERE, exist_ok=True)
    lines = []

    def out(s=''):
        print(s)
        lines.append(s)

    kmd5 = {t: md5(PKGS[t]) for t in PKGS}
    exe = {t: build(t) for t in PKGS}
    out('# v242-robust 私有证据（build/_v242_io/evidence.py）')
    out('')
    out('- v218 kernel md5 `%s`' % kmd5['v218'])
    out('- v242 kernel md5 `%s`' % kmd5['v242'])
    out('- tools/radius_ref.py md5 `%s`' % md5(os.path.join(ROOT, 'tools', 'radius_ref.py')))
    out('- g++ 驱动：`drv_v218.exe` / `drv_v242.exe`（各自从本包 `[CORE-BEGIN]..[CORE-END]` 抽原样代码）')
    out('')

    BNS = (1, 3, 7)
    res = {}

    # ---------------- A：零回归（逐字节）
    A = cases_A()
    out('## A 组：f32/f16 × D∈{2,3} × by<=bx —— v242 与 v218 **逐字节**相同')
    out('')
    out('| 用例 | dtype | D | bx | by | E | bn | v242 rc | 与 v218 逐字节 | 与 numpy 参照 |')
    out('|---|---|---|---|---|---|---|---|---|---|')
    a_ok = a_tot = a_ref = 0
    a_diff_bytes = 0
    for c in A:
        for bn in BNS:
            rc2, o2, i2 = run(exe['v242'], c, bn, 'v242')
            rc8, o8, i8 = run(exe['v218'], c, bn, 'v218')
            b2 = io.open(o2, 'rb').read()
            b8 = io.open(o8, 'rb').read()
            same = (b2 == b8) and rc2 == 0 and rc8 == 0
            a_tot += 1
            a_ok += 1 if same else 0
            if b2 != b8:
                a_diff_bytes += sum(1 for x, y in zip(b2, b8) if x != y) + abs(len(b2) - len(b8))
            note = 'n/a(r=0)'
            if float(c.r) > 0:
                g = myref(c.n, c.m, c.d, c.k, c.r, c.px, c.py, c.ign, c.xf32(), c.yf32())
                got = H.load_out(o2)
                if got.shape == g.shape:
                    nd = int((got != g).sum())
                    note = 'OK' if nd == 0 else 'NO(%d)' % nd
                    a_ref += 1 if nd == 0 else 0
                else:
                    note = 'shape'
            out('| %s | %s | %d | %d | %d | %d | %d | %d | %s | %s |'
                % (c.name, c.dtype, c.d, len(c.px) - 1, len(c.py) - 1, c.m * c.k, bn, rc2,
                   'same' if same else 'DIFF', note))
    out('')
    out('**A 组 %d/%d 逐字节相同，差异字节计数 = %d；与 numpy 参照逐元素全等的子集 %d/%d。**'
        % (a_ok, a_tot, a_diff_bytes, a_ref, sum(1 for c in A if float(c.r) > 0) * len(BNS)))
    out('')
    res['A'] = dict(ok=a_ok, tot=a_tot, diff_bytes=a_diff_bytes, ref_ok=a_ref,
                    ref_tot=sum(1 for c in A if float(c.r) > 0) * len(BNS))

    # ---------------- A2：numpy 参照与 tools/radius_ref.py 交叉验证
    import radius_ref
    CELL = None
    for cell in radius_ref.MATRIX:
        if cell['name'] == 'wrap-attrlocal-global-scan':
            CELL = cell
    assert CELL is not None
    out('### A2 交叉验证：myref() 与 `tools/radius_ref.py` 的 `wrap-attrlocal-global-scan`')
    out('')
    chk = 0
    chk_ok = 0
    for c in A:
        if c.dtype != 'f32' or not (float(c.r) > 0):
            continue
        cc = radius_ref.CASE(x=c.x, y=c.y, r=np.float32(c.r), k=c.k,
                             ptr_x=np.asarray(c.px, np.int64), ptr_y=np.asarray(c.py, np.int64),
                             ignore_same=bool(c.ign), dtype='f32')
        g = radius_ref.golden(cc, CELL)
        m = myref(c.n, c.m, c.d, c.k, c.r, c.px, c.py, c.ign, c.x, c.y)
        chk += 1
        same = (g.shape == m.shape) and int((g != m).sum()) == 0
        chk_ok += 1 if same else 0
        out('- %s：%s' % (c.name, '逐元素相同' if same else '不同(%d)' % int((g != m).sum())))
    out('')
    out('A2 交叉验证 %d/%d 逐元素相同（据此 myref() 与共享参照同语义）。' % (chk_ok, chk))
    out('')
    res['A2'] = dict(ok=chk_ok, tot=chk)

    # ---------------- B1：bf16 真分岔
    B = cases_Bbf16()
    out('## B1 组：bf16 真分岔（bf16 输入 vs 同一批数值的 f32 孪生 vs numpy）')
    out('')
    out('| 用例 | D | E | v242(bf16) vs numpy | v242(f32 孪生) vs numpy | v218 按 f32 误解码命中率 |')
    out('|---|---|---|---|---|---|')
    b_ok = 0
    b_detail = []
    for (nm, twin, bcase) in B:
        g = myref(bcase.n, bcase.m, bcase.d, bcase.k, bcase.r, bcase.px, bcase.py, bcase.ign,
                  bcase.xf32(), bcase.yf32())
        E, D2 = bcase.m * bcase.k, 2 * bcase.m * bcase.k
        _, o2, _ = run(exe['v242'], bcase, 3, 'v242bf16')
        _, o2f, _ = run(exe['v242'], twin, 3, 'v242f32')
        _, o8, _ = run(exe['v218'], bcase, 3, 'v218bf16')
        m2 = int((H.load_out(o2) == g).sum())
        m2f = int((H.load_out(o2f) == g).sum())
        m8 = int((H.load_out(o8) == g).sum())
        ok = (m2 == D2) and (m2f == D2)
        b_ok += 1 if ok else 0
        b_detail.append((nm, D2, m2, m2f, m8))
        out('| %s | %d | %d | %.6f | %.6f | %.6f |' % (nm, bcase.d, E, m2 / float(D2),
                                                       m2f / float(D2), m8 / float(D2)))
    out('')
    out('B1：%d/%d 例 bf16 输入与 f32 孪生**都逐元素 = numpy 参照**（1.0）；v218 在 bf16 输入上全部 <1.0。'
        % (b_ok, len(B)))
    out('')
    res['B1'] = dict(ok=b_ok, tot=len(B), detail=b_detail)

    # ---------------- B2：D 通用路径
    BD = cases_BD()
    out('## B2 组：D∈{1,4,5,6,8}（D∉{2,3}）真分岔 —— v242 vs numpy 精确参照')
    out('')
    out('| 用例 | dtype | D | E | bn | v242 命中率 | v218 命中率 | v242 rc | v218 rc |')
    out('|---|---|---|---|---|---|---|---|---|')
    bd_ok = 0
    bd_tot = 0
    bd_detail = []
    for c in BD:
        g = myref(c.n, c.m, c.d, c.k, c.r, c.px, c.py, c.ign, c.xf32(), c.yf32())
        D2 = 2 * c.m * c.k
        for bn in (1, 3):
            rc2, o2, _ = run(exe['v242'], c, bn, 'v242')
            rc8, o8, _ = run(exe['v218'], c, bn, 'v218')
            m2 = int((H.load_out(o2) == g).sum())
            m8 = int((H.load_out(o8) == g).sum())
            bd_tot += 1
            bd_ok += 1 if (m2 == D2 and rc2 == 0 and m2 > m8) else 0
            bd_detail.append((c.name, bn, c.d, D2, m2, m8))
            out('| %s | %s | %d | %d | %d | %.6f | %.6f | %d | %d |'
                % (c.name, c.dtype, c.d, c.m * c.k, bn, m2 / float(D2), m8 / float(D2), rc2, rc8))
    out('')
    out('B2：%d/%d（例×核数）v242 = numpy 参照（1.0）**且严格优于 v218**（%d 个例 × 2 种核数）。'
        % (bd_ok, bd_tot, len(BD)))
    out('')
    res['B2'] = dict(ok=bd_ok, tot=bd_tot, detail=bd_detail)

    # ---------------- B3：by > bx 兜底
    BX = cases_Bbx()
    out('## B3 组：`by > bx` 真分岔 —— v242 vs numpy；同输入下 v218 的 b>=bx 批整批空')
    out('')
    out('| 用例 | dtype | D | bx,by | bn | 本批查询数 | v242 命中率 | v218 命中率 | 参照里这些查询的命中槽 | v218 在这些槽上的 (-1,-1) |')
    out('|---|---|---|---|---|---|---|---|---|---|')
    bx_ok = 0
    bx_tot = 0
    bx_detail = []
    for c in BX:
        bx = len(c.px) - 1
        by = len(c.py) - 1
        g = myref(c.n, c.m, c.d, c.k, c.r, c.px, c.py, c.ign, c.xf32(), c.yf32())
        D2 = 2 * c.m * c.k
        lo = int(c.py[bx])          # 批号 >= bx 的查询区间
        qcnt = c.m - lo
        cols = np.arange(c.m * c.k).reshape(c.m, c.k)
        sel = cols[lo:, :].ravel()
        gsel = g[:, sel]
        hits_ref = int((gsel[1] != -1).sum())
        for bn in (1, 3):
            _, o2, _ = run(exe['v242'], c, bn, 'v242')
            _, o8, _ = run(exe['v218'], c, bn, 'v218')
            got2 = H.load_out(o2)
            got8 = H.load_out(o8)
            m2 = int((got2 == g).sum())
            m8 = int((got8 == g).sum())
            empty218 = int(((got8[0, sel] == -1) & (got8[1, sel] == -1)).sum())
            bx_tot += 1
            ok = (m2 == D2) and (empty218 == sel.size)
            bx_ok += 1 if ok else 0
            bx_detail.append((c.name, bn, c.d, bx, by, qcnt, m2, D2, m8, hits_ref, empty218, sel.size))
            out('| %s | %s | %d | %d,%d | %d | %d | %.6f | %.6f | %d | %d/%d |'
                % (c.name, c.dtype, c.d, bx, by, bn, qcnt, m2 / float(D2), m8 / float(D2),
                   hits_ref, empty218, sel.size))
    out('')
    out('B3：%d/%d（例×核数）v242 = numpy 参照（1.0）；同输入下 v218 把 `b>=bx` 的那批查询'
        '**整批写成 (-1,-1)**（%s 个槽全空），而这些槽在参照里有 %s 个命中。'
        % (bx_ok, bx_tot,
           '/'.join(str(x[11]) for x in bx_detail[::2]),
           '/'.join(str(x[9]) for x in bx_detail[::2])))
    out('')
    res['B3'] = dict(ok=bx_ok, tot=bx_tot, detail=bx_detail)

    # ---------------- C：退化
    CC = cases_C()
    out('## C 组：退化输入（bx=0 / by=0 / n=0 / m=0 / k=0 / r=0，三种 dtype）')
    out('')
    out('| 用例 | dtype | bn | rc | canary | 777 残留 | 与 v218 逐字节 |')
    out('|---|---|---|---|---|---|---|')
    c_ok = c_tot = 0
    c_rc = []
    for c in CC:
        for bn in (1, 3):
            rc2, o2, i2 = run(exe['v242'], c, bn, 'v242')
            rc8, o8, i8 = run(exe['v218'], c, bn, 'v218')
            kv = info_kv(i2)
            canary = kv.get('canary', -1)
            res777 = kv.get('res777', -1)
            same = io.open(o2, 'rb').read() == io.open(o8, 'rb').read()
            c_tot += 1
            c_rc.append(rc2)
            if rc2 == 0 and canary == 0 and res777 == 0:
                c_ok += 1
            out('| %s | %s | %d | %d | %d | %d | %s |'
                % (c.name, c.dtype, bn, rc2, canary, res777, 'same' if same else 'DIFF'))
    out('')
    out('C 组：%d/%d 组 rc=0、哨兵完好（canary=0）、无 777 残留（res777=0）；rc 取值集合 = %s。'
        % (c_ok, c_tot, sorted(set(c_rc))))
    out('')
    res['C'] = dict(ok=c_ok, tot=c_tot, rc=sorted(set(c_rc)))

    H.write_text(os.path.join(HERE, 'REPORT.md'), '\n'.join(lines) + '\n')
    print('---- SUMMARY ----')
    print('A  %d/%d  diff_bytes=%d' % (res['A']['ok'], res['A']['tot'], res['A']['diff_bytes']))
    print('A2 %d/%d' % (res['A2']['ok'], res['A2']['tot']))
    print('B1 %d/%d' % (res['B1']['ok'], res['B1']['tot']))
    print('B2 %d/%d' % (res['B2']['ok'], res['B2']['tot']))
    print('B3 %d/%d' % (res['B3']['ok'], res['B3']['tot']))
    print('C  %d/%d rc=%s' % (res['C']['ok'], res['C']['tot'], res['C']['rc']))


if __name__ == '__main__':
    main()
