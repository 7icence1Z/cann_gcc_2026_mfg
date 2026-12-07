"""v572-scratch-floor 语义自检（本地，非性能证据）

三件事：
  1. kernel_alg()  —— 内核里那套控制流（cp 分趟 / 1024 分块 / 头 cw 计数 / 尾回绕 / 填空）
                     的 numpy 逐句移植；
  2. spec()        —— 题面 + AGENTS §0① 的直给定义（全数组升序 F、头 = F[0:c]、尾 = C++A）；
  3. radius_ref    —— 冻结 oracle（单批下所有 cell 等价，所以能拿它当第三方对拍）。

判定：
  * 单批（bx<=1）：kernel_alg == spec == radius_ref（逐槽）—— 6/8 用例走这条路径；
  * 多批（bx>1） ：kernel_alg == spec（§0① 口径）；与 radius_ref 的 wrap cell 的差
                  是**已知的刻意分歧**（§0① 头用全局升序，wrap cell 用 B++C++A），只报不判负。
"""
import sys

import numpy as np

sys.path.insert(0, r'D:\cann_gcc_2026_mfg\tools')
import radius_ref as R  # noqa: E402

CP = 1024      # 内核半径（真机由 host 按 UB 预算算，这里故意取小值以覆盖多趟）
SG = 1024
KQ = 512


def quant(x, dtype):
    if dtype == 'f16':
        return np.asarray(x, dtype=np.float16).astype(np.float32)
    return np.asarray(x, dtype=np.float32)


def kernel_alg(x, y, r2, k, ptr_x, ptr_y, ign, cp=CP):
    """内核控制流的 numpy 移植：纯回绕序 L = [xb,n) ++ [0,xb)，前缀截断到 K。"""
    n = len(x)
    m = len(y)
    dd = x.shape[1]
    bx = len(ptr_x) - 1
    by = len(ptr_y) - 1
    out = np.full((2, m * k), -1, np.int64)
    if k == 0 or n == 0 or m == 0:
        return out
    for q in range(m):
        if bx > 1:
            b = 0
            for i in range(by):
                if ptr_y[i] <= q:
                    b = i
            if b >= bx:
                b = bx - 1
            xb = min(int(ptr_x[b]), n)
        else:
            xb = 0
        cnt = 0
        stop = False
        for lo, hi in ((xb, n), (0, xb)):
            if stop or lo >= hi:
                continue
            for base in range((lo // cp) * cp, hi, cp):
                if stop:
                    break
                ln = min(cp, n - base)
                s0 = max(lo - base, 0)
                s1 = min(hi, base + ln) - base
                if s0 >= s1:
                    continue
                for off in range((s0 // SG) * SG, s1, SG):
                    if stop:
                        break
                    nv = min(SG, s1 - off)
                    seg = x[base + off:base + off + nv]
                    d2 = np.zeros(nv, np.float32)
                    for d in range(dd):
                        t = (seg[:, d] - np.float32(y[q][d])).astype(np.float32)
                        d2 = (d2 + (t * t).astype(np.float32)).astype(np.float32)
                    hit = d2 <= np.float32(r2)
                    for t in np.nonzero(hit)[0]:
                        j = base + off + int(t)
                        if j < lo:
                            continue
                        if ign and j == q:
                            continue
                        out[0][q * k + cnt] = q
                        out[1][q * k + cnt] = j
                        cnt += 1
                        if cnt >= k:
                            stop = True
                            break
    return out


def spec(x, y, r2, k, ptr_x, ptr_y, ign):
    """题面口径的暴力实现：回绕序 [xb,n) ++ [0,xb) 取前 K（= wrap cell 直给定义）。"""
    n = len(x)
    m = len(y)
    dd = x.shape[1]
    bx = len(ptr_x) - 1
    by = len(ptr_y) - 1
    out = np.full((2, m * k), -1, np.int64)
    if k == 0 or n == 0 or m == 0:
        return out
    for q in range(m):
        d2 = np.zeros(n, np.float32)
        for d in range(dd):
            t = (x[:, d] - np.float32(y[q][d])).astype(np.float32)
            d2 = (d2 + (t * t).astype(np.float32)).astype(np.float32)
        if bx > 1:
            b = 0
            for i in range(by):
                if ptr_y[i] <= q:
                    b = i
            if b >= bx:
                b = bx - 1
            xb = min(int(ptr_x[b]), n)
        else:
            xb = 0
        seq = np.concatenate((np.arange(xb, n), np.arange(0, xb)))
        row = [int(j) for j in seq
               if d2[j] <= np.float32(r2) and not (ign and j == q)][:k]
        for t, j in enumerate(row):
            out[0][q * k + t] = q
            out[1][q * k + t] = j
    return out


def mk(x, y, r, k, ptx, pty, ign=False, dtype='f32'):
    return R._mk_case(quant(x, dtype), quant(y, dtype), r, k, ptx, pty, ign, dtype)


def run(name, x, y, r, k, ptx, pty, ign=False, dtype='f32', cp=CP, expect_ref=True):
    c = mk(x, y, r, k, ptx, pty, ign, dtype)
    r2 = np.float32(r * r) if r > 0 else -1.0
    ka = kernel_alg(c.x, c.y, r2, k, c.ptr_x, c.ptr_y, ign, cp)
    sp = spec(c.x, c.y, r2, k, c.ptr_x, c.ptr_y, ign)
    ok_sp = np.array_equal(ka, sp)
    msg = []
    if not ok_sp:
        bad = np.nonzero((ka != sp).any(0))[0]
        msg.append('kernel!=spec cols=%s' % (bad[:8].tolist(),))
    ok_ref = None
    if expect_ref:
        ref = R.golden(c, 'wrap-attr-global-scan-beyondclamp')
        ok_ref = np.array_equal(ka, ref)
        if not ok_ref:
            bad = np.nonzero((ka != ref).any(0))[0]
            msg.append('kernel!=ref cols=%s' % (bad[:8].tolist(),))
    tag = 'OK ' if (ok_sp and ok_ref is not False) else 'FAIL'
    print('%-34s %s  filled=%d  %s' % (name, tag, int((ka[1] >= 0).sum()), ' '.join(msg)))
    return ok_sp and ok_ref is not False


def main():
    rng = np.random.RandomState(20261122)
    allok = True

    def pts(n, d, lo, hi):
        return rng.uniform(lo, hi, size=(n, d))

    # ---- 单批：6/8 用例走这条路径，与冻结 oracle 逐槽对拍 ----
    cases = []
    x = pts(1025, 3, 0, 2); y = pts(75, 3, 0, 2)
    cases.append(('c1 fp32 D3 n1025 m75 k32', x, y, 0.30, 32, [0, 1025], [0, 75], False, 'f32'))
    x = pts(2048, 2, 0, 4); y = pts(1025, 2, 0, 4)
    cases.append(('c3 fp32 D2 n2048 m1025 k64', x, y, 0.40, 64, [0, 2048], [0, 1025], False, 'f32'))
    x = pts(1025, 3, 0, 2); y = pts(75, 3, 0, 2)
    cases.append(('c7 f16 D3 n1025 m75 k32', x, y, 0.30, 32, [0, 1025], [0, 75], False, 'f16'))
    x = pts(1025, 2, 0, 2); y = x.copy()          # ign：同点集
    cases.append(('ign f32 D2 n1025 m1025 k16', x, y, 0.20, 16, [0, 1025], [0, 1025], True, 'f32'))
    cases.append(('ign f16 D2 n1025 m1025 k16', x, y, 0.20, 16, [0, 1025], [0, 1025], True, 'f16'))
    x = pts(300, 2, 0, 1); y = pts(7, 2, 0, 1)
    cases.append(('dense fp32 n300 k8', x, y, 9.9, 8, [0, 300], [0, 7], False, 'f32'))
    cases.append(('k>n fp32 n300 m7 k512', x, y, 9.9, 512, [0, 300], [0, 7], False, 'f32'))
    cases.append(('r=0  fp32 n300 m7 k8', x, y, 0.0, 8, [0, 300], [0, 7], False, 'f32'))
    cases.append(('n=1  fp32 n1 m1 k4', x[:1], y[:1], 9.9, 4, [0, 1], [0, 1], False, 'f32'))
    cases.append(('sparse fp32 n4097 m13 k32', pts(4097, 3, 0, 50), pts(13, 3, 0, 50), 0.5, 32,
                  [0, 4097], [0, 13], False, 'f32'))
    for nm, xx, yy, rr, kk, px, py, ig, dt in cases:
        for cp in (CP, 256, 100000):
            allok &= run('%s cp=%d' % (nm, cp), xx, yy, rr, kk, px, py, ig, dt, cp)

    # ---- 多批：只与 §0① 口径对拍（与 wrap cell 的分歧是刻意选择）----
    x = pts(1500, 2, 0, 20); y = pts(20, 2, 0, 20)
    ptx = [0, 700, 1500]; pty = [0, 10, 20]
    for kk, rr in ((32, 2.0), (8, 0.6), (32, 0.15)):
        for cp in (CP, 256):
            allok &= run('c2-like k%d r%.2f cp%d' % (kk, rr, cp), x, y, rr, kk, ptx, pty,
                         False, 'f32', cp, expect_ref=True)
    # c8：bx=1 但 by=2（题面：单 batch 传 px=[0,N] ⇒ 窗口恒 [0,n)）
    x = pts(1025, 2, 0, 20); y = pts(20, 2, 0, 20)
    for cp in (CP, 256):
        allok &= run('c8-like f16 bx1 by2 cp%d' % cp, x, y, 1.2, 32, [0, 1025], [0, 10, 20],
                     False, 'f16', cp)

    print('\nRESULT:', 'ALL PASS' if allok else 'FAIL')
    return 0 if allok else 1


if __name__ == '__main__':
    sys.exit(main())
