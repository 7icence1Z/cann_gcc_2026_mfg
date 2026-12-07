import io

P = r'ops\radius\v2157-c6-csr-optc\op_kernel\radius.cpp'
s = io.open(P, encoding='utf-8', newline='').read()

OLD = '''    if (rowB > 64) { rowB = 64; }        // [v2051] 记账栈数组上界（`kk8 >= 32` ⇒ 实际上 <= 64，恒不触发）
'''
NEW = '''    if (rowB > 64) { rowB = 64; }        // [v2051] 记账栈数组上界（`kk8 >= 32` ⇒ 实际上 <= 64，恒不触发）
    //   [v2157 · KEYFIX2] `!kW` 档 `qa == 1` ⇒ 下面这行是 no-op（c3/c4/c5 指令序列不变）；
    //   `kW` 档批起点必须是 `qa` 的整倍数，否则 `o0` 批量写的基址 `(q0+tb)*kk*8` 不落 32 B。
    rowB = (rowB / qa) * qa; if (rowB < qa) { rowB = qa; }
    if (kW) {
        //   [v2157 · KEYFIX2] 周期掩码（`rst` 个槽里只保留前 `kk` 个）——上一版把它放在垫存区回读里，
        //   垫存区删除后，只剩 `o0` 批量写需要它把 `nb*rst` 压成 `nb*kk`。
        int32_t nwp = 1;
        {
            int32_t ga = rst, gb = 32;
            while (gb != 0) { const int32_t gt = ga % gb; ga = gb; gb = gt; }
            nwp = rst / (ga > 0 ? ga : 1);
        }
        int32_t pat[8]; pat[0] = 0; pat[1] = 0; pat[2] = 0; pat[3] = 0;
        pat[4] = 0; pat[5] = 0; pat[6] = 0; pat[7] = 0;
        for (int32_t p = 0; p < nwp * 32; ++p) {
            if ((p % rst) < (int32_t)kk) {
                pat[p >> 5] |= (int32_t)(1u << (uint32_t)(V352_LSB ? (p & 31) : (31 - (p & 31))));
            }
        }
        LocalTensor<int32_t> mw = u.msk.template ReinterpretCast<int32_t>();
        for (int32_t t = 0; t < ((rowB * rst + 31) >> 5); ++t) { mw.SetValue((uint32_t)t, pat[t % nwp]); }
        PipeBarrier<PIPE_ALL>();
    }
'''
assert s.count(OLD) == 1
s = s.replace(OLD, NEW)
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('ok bytes', len(s.encode('utf-8')))
