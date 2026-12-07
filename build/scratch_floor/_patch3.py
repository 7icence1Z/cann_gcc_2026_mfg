import io

p = r'D:\cann_gcc_2026_mfg\ops\radius\v572-scratch-floor\op_kernel\radius.cpp'
s = io.open(p, encoding='utf-8', newline='').read()

# ---------- 1. 头注释：语义改成回绕序 ----------
old_hdr = """// 语义（题面 data/statements.md L242-L312 为准）：
//   b = max{i | py[i] <= q}（上限 by-1）；bx>1 时窗口 [px[b], px[b+1])，bx==1 时窗口恒 [0,n)
//   （题面 L267/L268：单 batch 传 px=[0,N]）。
//   头 = 全数组 [0,n) 升序命中的前 min(c,K) 个（c = 窗口内命中数）；
//   c < K 时尾 = 从 xbe 回绕（[xbe,n) 升序 ++ [0,xb) 升序）补满 K；空槽两行写 (-1,-1)。
//   bx==1 时 c == 全部命中数、尾段为空 ⇒ 上式退化成「全局升序前 K」，与单批语义逐槽等价。"""
new_hdr = """// 语义（题面 data/statements.md L242-L312 + AGENTS §0① 定案；已与冻结 oracle 逐槽对拍）：
//   b = max{i | py[i] <= q}（上限 by-1）；b >= bx 时**钳到 bx-1**（beyond='clamp_last'）；
//   xb = px[b]。bx==1 时 xb 恒为 0（题面 L267/L268 把端点钉死为 [0,N]，基线 seg 门也只认 bx>1）
//   ⇒ 单批 7 格一次 ptr 的 GM 读都不做。
//   扫描序 = 回绕序 L = [xb,n) 升序 ++ [0,xb) 升序，取前 K 个命中（前缀截断，允许早退）；
//   命中 = d2 <= r*r（闭区间，fp32 算），ignore_same_index 剔除全局 j == q；空槽两行写 (-1,-1)。
//   xb==0 ⇒ 退化成「全局升序前 K」，纯单批语义。"""
assert s.count(old_hdr) == 1
s = s.replace(old_hdr, new_hdr)

# ---------- 2. Process：只算 xb，丢掉 xbe ----------
old_call = """                uint32_t xb = 0;
                uint32_t xbe = n;
                if (t.bx > 1u) {
                    uint32_t b = 0;
                    for (uint32_t i = 0; i < t.by; ++i) {
                        if (pyGm_.GetValue(i) <= (int64_t)q) {
                            b = i;
                        }
                    }
                    if (b >= t.bx) {
                        b = t.bx - 1u;
                    }
                    xb = (uint32_t)pxGm_.GetValue(b);
                    xbe = (b + 1u < t.bx) ? (uint32_t)pxGm_.GetValue(b + 1u) : n;
                }
                RunOne(t, q, (q - qs) * dd, xb, xbe, cp);"""
new_call = """                // bx==1：题面把 px 钉死为 [0,n]、基线 seg 门只认 bx>1 ⇒ 一次 ptr 的 GM 读都不做
                uint32_t xb = 0;
                if (t.bx > 1u) {
                    uint32_t b = 0;
                    for (uint32_t i = 0; i < t.by; ++i) {
                        if (pyGm_.GetValue(i) <= (int64_t)q) {
                            b = i;
                        }
                    }
                    if (b >= t.bx) {
                        b = t.bx - 1u;   // beyond='clamp_last'
                    }
                    xb = (uint32_t)pxGm_.GetValue(b);
                    if (xb > n) {
                        xb = n;
                    }
                }
                RunOne(t, q, (q - qs) * dd, xb, cp);"""
assert s.count(old_call) == 1, s.count(old_call)
s = s.replace(old_call, new_call)

# ---------- 3. RunOne 整体替换 ----------
a = s.index('    // ------------------------------------------------------------------\n'
            '    // 单条查询')
b = s.index('private:\n    TPipe pipe_;')
new_runone = '''    // ------------------------------------------------------------------
    // 单条查询：回绕序 [xb,n) ++ [0,xb) 取前 K 个命中，写不满的槽铺 (-1,-1)
    // ------------------------------------------------------------------
    __aicore__ inline void RunOne(const RadiusTilingData &t, uint32_t q, uint32_t yi, uint32_t xb,
                                  uint32_t cp) {
        const uint32_t n = t.n;
        const uint32_t k = t.k;
        const uint32_t dd = t.dd;
        const bool ign = (t.ign != 0u);

        const float y0 = yf_.GetValue(yi);
        const float y1 = yf_.GetValue(yi + 1u);
        const float y2 = (dd == 3u) ? yf_.GetValue(yi + 2u) : 0.0f;

        uint32_t cnt = 0;
        bool stop = false;
        // 两个区间：[xb,n) 然后回绕 [0,xb)；xb==0 时第二段为空（单批主路径）
        for (uint32_t ri = 0; ri < 2u && !stop; ++ri) {
            const uint32_t lo = (ri == 0u) ? xb : 0u;
            const uint32_t hi = (ri == 0u) ? n : xb;
            if (lo >= hi) {
                continue;
            }
            for (uint32_t base = (lo / cp) * cp; base < hi && !stop; base += cp) {
                const uint32_t len = Minu(cp, n - base);
                EnsureSoa(base, len, dd, cp);
                const uint32_t s0 = (lo > base) ? (lo - base) : 0u;
                const uint32_t s1 = Minu(hi, base + len) - base;
                if (s0 >= s1) {
                    continue;
                }
                for (uint32_t off = (s0 / radius_plan::kSg) * radius_plan::kSg;
                     off < s1 && !stop; off += radius_plan::kSg) {
                    const uint32_t nv = Minu(radius_plan::kSg, s1 - off);
                    MaskChunk(y0, y1, y2, dd, off, cp, t.r2);
                    const uint32_t words = (nv + 31u) >> 5u;
                    const uint32_t absBase = base + off;
                    for (uint32_t w = 0; w < words && !stop; ++w) {
                        uint32_t bits = (uint32_t)mw_.GetValue(w);
                        if (w + 1u == words && (nv & 31u) != 0u) {
                            bits &= ((1u << (nv & 31u)) - 1u);
                        }
                        uint32_t bit = 0;
                        while (bits != 0u) {
                            if ((bits & 1u) != 0u) {
                                const uint32_t j = absBase + w * 32u + bit;
                                if (j >= lo && !(ign && j == q)) {
                                    Put(q, cnt, (int64_t)j);
                                    ++cnt;
                                    if (cnt >= k) {
                                        stop = true;
                                        break;
                                    }
                                }
                            }
                            bits >>= 1u;
                            ++bit;
                        }
                    }
                }
            }
        }
        if (cnt < k) {
            FillEmpty(q, cnt, k);
        }
    }

'''
s = s[:a] + new_runone + s[b:]
io.open(p, 'w', encoding='utf-8', newline='').write(s)
print('ok', len(s))
