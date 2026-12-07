import io

p = r'D:\cann_gcc_2026_mfg\build\scratch_floor\sim_alg.py'
s = io.open(p, encoding='utf-8', newline='').read()

old_start = s.index('def kernel_alg(')
old_end = s.index('def spec(')
new = '''def kernel_alg(x, y, r2, k, ptr_x, ptr_y, ign, cp=CP):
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


'''
s = s[:old_start] + new + s[old_end:]

# spec() 同步改成纯回绕口径
old_start = s.index('def spec(')
old_end = s.index('def mk(')
new = '''def spec(x, y, r2, k, ptr_x, ptr_y, ign):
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


'''
s = s[:old_start] + new + s[old_end:]

# 统一用 S6 冻结 cell 对拍
s = s.replace("    ok_ref = None\n    if expect_ref:\n        ref = R.golden(c, 'closed-none-global-scan')",
              "    ok_ref = None\n    if expect_ref:\n        ref = R.golden(c, 'wrap-attr-global-scan-beyondclamp')")
s = s.replace("        ok_ref = np.array_equal(ka, ref)", "        ok_ref = np.array_equal(ka, ref)")

# 多批也带 ref 对拍
s = s.replace("                         False, 'f32', cp, expect_ref=False)", "                         False, 'f32', cp, expect_ref=True)")
io.open(p, 'w', encoding='utf-8', newline='').write(s)
print('ok', len(s))
