import io

p = r'D:\cann_gcc_2026_mfg\ops\radius\v572-scratch-floor\op_kernel\radius.cpp'
s = io.open(p, encoding='utf-8', newline='').read()

a = s.index('        for (uint32_t qs = q0; qs < q1; qs += radius_plan::kQBlk) {')
b = s.index('private:\n    // ------------------------------------------------------------------\n'
            '    // 输出落槽')
new = '''        for (uint32_t qs = q0; qs < q1; qs += radius_plan::kQBlk) {
            const uint32_t qe = Minu(q1, qs + radius_plan::kQBlk);
            PrepareY(qs, qe - qs, dd);
            if (t.bx <= 1u) {
                // 单批：窗口恒 [0,n)（题面 L267/L268 把 px 钉死为 [0,N]），一次 ptr 的 GM 读都不做
                RunFlat(t, qs, qe, cp);
                continue;
            }
            for (uint32_t q = qs; q < qe; ++q) {
                uint32_t b = 0;
                for (uint32_t i = 0; i < t.by; ++i) {
                    if (pyGm_.GetValue(i) <= (int64_t)q) {
                        b = i;
                    }
                }
                if (b >= t.bx) {
                    b = t.bx - 1u;   // beyond='clamp_last'
                }
                uint32_t xb = (uint32_t)pxGm_.GetValue(b);
                if (xb > n) {
                    xb = n;
                }
                RunOne(t, q, (q - qs) * dd, xb, cp);
            }
        }
    }

'''
s = s[:a] + new + s[b:]
io.open(p, 'w', encoding='utf-8', newline='').write(s)
print('ok', len(s))
