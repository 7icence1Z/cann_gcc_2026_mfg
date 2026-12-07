import io

p = r'D:\cann_gcc_2026_mfg\ops\radius\v572-scratch-floor\op_kernel\radius.cpp'
s = io.open(p, encoding='utf-8', newline='').read()

# ---------- 1. Process 里的分派 ----------
old = """                RunOne(t, q, (q - qs) * dd, xb, cp);
            }
        }
    }"""
new = """                if (t.bx <= 1u) {
                    continue;   // 单批走 RunFlat（pass 外层，反交错按趟摊给整块查询）
                }
                RunOne(t, q, (q - qs) * dd, xb, cp);
            }
            if (t.bx <= 1u) {
                RunFlat(t, qs, qe, cp);
            }
        }
    }"""
assert s.count(old) == 1
s = s.replace(old, new)

# ---------- 2. ScanChunk + RunFlat + RunOne 整段替换 ----------
a = s.index('    // ------------------------------------------------------------------\n'
            '    // 单条查询')
b = s.index('private:\n    TPipe pipe_;')
new_code = r'''    // 扫一个 chunk：把 [absBase, absBase+nv) 内 j >= lo 的命中从槽 cnt 起顺序写入，
    // 返回新的 cnt（命中满 k 即返回）。掩码已由 MaskChunk 算好并等过 PIPE_ALL。
    __aicore__ inline uint32_t ScanChunk(uint32_t q, uint32_t lo, uint32_t absBase, uint32_t nv,
                                         uint32_t cnt, uint32_t k, bool ign) {
        const uint32_t words = (nv + 31u) >> 5u;
        const uint32_t tb = nv & 31u;
        for (uint32_t w = 0; w < words; ++w) {
            uint32_t bits = (uint32_t)mw_.GetValue(w);
            if (w + 1u == words && tb != 0u) {
                bits &= ((1u << tb) - 1u);
            }
            uint32_t bit = 0;
            while (bits != 0u) {
                if ((bits & 1u) != 0u) {
                    const uint32_t j = absBase + w * 32u + bit;
                    if (j >= lo && !(ign && j == q)) {
                        Put(q, cnt, (int64_t)j);
                        ++cnt;
                        if (cnt >= k) {
                            return cnt;
                        }
                    }
                }
                bits >>= 1u;
                ++bit;
            }
        }
        return cnt;
    }

    // ------------------------------------------------------------------
    // 单批路径（bx == 1，8 格里的 7 格）：窗口恒 [0,n)，pass 外层 + 查询内层
    //   ⇒ 反交错/搬运按趟只付一次，摊给本核整块查询；查询各自计数、各自早退。
    // ------------------------------------------------------------------
    __aicore__ inline void RunFlat(const RadiusTilingData &t, uint32_t qs, uint32_t qe, uint32_t cp) {
        const uint32_t n = t.n;
        const uint32_t k = t.k;
        const uint32_t dd = t.dd;
        const bool ign = (t.ign != 0u);
        const int32_t kk = (int32_t)k;
        LocalTensor<int32_t> cnts = cntBuf_.Get<int32_t>();
        const uint32_t qn = qe - qs;
        for (uint32_t i = 0; i < qn; ++i) {
            cnts.SetValue(i, 0);
        }
        for (uint32_t base = 0; base < n; base += cp) {
            const uint32_t len = Minu(cp, n - base);
            EnsureSoa(base, len, dd, cp);
            bool allFull = true;
            for (uint32_t q = qs; q < qe; ++q) {
                int32_t c = cnts.GetValue(q - qs);
                if (c >= kk) {
                    continue;
                }
                allFull = false;
                const uint32_t yi = (q - qs) * dd;
                const float y0 = yf_.GetValue(yi);
                const float y1 = yf_.GetValue(yi + 1u);
                const float y2 = (dd == 3u) ? yf_.GetValue(yi + 2u) : 0.0f;
                for (uint32_t off = 0; off < len; off += radius_plan::kSg) {
                    const uint32_t nv = Minu(radius_plan::kSg, len - off);
                    MaskChunk(y0, y1, y2, dd, off, cp, t.r2);
                    c = (int32_t)ScanChunk(q, 0u, base + off, nv, (uint32_t)c, k, ign);
                    if (c >= kk) {
                        break;
                    }
                }
                cnts.SetValue(q - qs, c);
            }
            if (allFull) {
                break;
            }
        }
        for (uint32_t q = qs; q < qe; ++q) {
            const int32_t c = cnts.GetValue(q - qs);
            if (c < kk) {
                FillEmpty(q, (uint32_t)c, k);
            }
        }
    }

    // ------------------------------------------------------------------
    // 多批路径（bx > 1，只有 c2，每核 1 条查询）：回绕序 [xb,n) ++ [0,xb) 取前 K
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
                    cnt = ScanChunk(q, lo, base + off, nv, cnt, k, ign);
                    if (cnt >= k) {
                        stop = true;
                    }
                }
            }
        }
        if (cnt < k) {
            FillEmpty(q, cnt, k);
        }
    }

'''
s = s[:a] + new_code + s[b:]

# ---------- 3. cntBuf_ 回归 ----------
s = s.replace("        pipe_.InitBuffer(tabBuf_, 256u);",
              "        pipe_.InitBuffer(tabBuf_, 256u);\n"
              "        pipe_.InitBuffer(cntBuf_, radius_plan::Align32(radius_plan::kQBlk * 4u));")
s = s.replace("    TBuf<TPosition::VECCALC> tabBuf_;",
              "    TBuf<TPosition::VECCALC> tabBuf_;\n    TBuf<TPosition::VECCALC> cntBuf_;")
io.open(p, 'w', encoding='utf-8', newline='').write(s)
print('ok', len(s))
