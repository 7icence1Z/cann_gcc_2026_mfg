// D2 FP32 owner-local grouping. Exact per-query selection is extracted from
// the pinned GridScan below by gen_qbox_v468.py.
struct RadiusQBoxBins {
    enum { Count = RADIUS_QBOX_SIDE * RADIUS_QBOX_SIDE };
    int16_t head[Count], next[GRID_QMAX];
    float l0[Count], h0[Count], l1[Count], h1[Count];

    __aicore__ inline int Axis(float v, float lo, float span) {
        const float z = v - lo;
        if (RADIUS_QBOX_SIDE == 2) { return z >= .5f * span ? 1 : 0; }
        if (z >= .5f * span) { return z >= .75f * span ? 3 : 2; }
        return z >= .25f * span ? 1 : 0;
    }

    __aicore__ inline bool Build(LocalTensor<float> &y0, LocalTensor<float> &y1, int64_t nq) {
        float ll0 = y0.GetValue(0), hh0 = ll0, ll1 = y1.GetValue(0), hh1 = ll1;
        for (int64_t q = 0; q < nq; ++q) {
            const float x = y0.GetValue((uint32_t)q), y = y1.GetValue((uint32_t)q);
            if (!(x >= -0x1p50f && x <= 0x1p50f && y >= -0x1p50f && y <= 0x1p50f)) {
                return false;
            }
            if (x < ll0) { ll0 = x; } if (x > hh0) { hh0 = x; }
            if (y < ll1) { ll1 = y; } if (y > hh1) { hh1 = y; }
        }
        for (int b = 0; b < Count; ++b) { head[b] = -1; }
        const float s0 = hh0 - ll0, s1 = hh1 - ll1;
        for (int64_t q = nq; q > 0;) {
            --q;
            const float x = y0.GetValue((uint32_t)q), y = y1.GetValue((uint32_t)q);
            const int b = Axis(x, ll0, s0) + RADIUS_QBOX_SIDE * Axis(y, ll1, s1);
            next[q] = head[b];
            if (head[b] < 0) { l0[b] = h0[b] = x; l1[b] = h1[b] = y; }
            else {
                if (x < l0[b]) { l0[b] = x; } if (x > h0[b]) { h0[b] = x; }
                if (y < l1[b]) { l1[b] = y; } if (y > h1[b]) { h1[b] = y; }
            }
            head[b] = (int16_t)q;
        }
        return true;
    }
};

__aicore__ inline void RadiusQBoxAxis(LocalTensor<float> &dst, LocalTensor<float> &tmp,
                                    LocalTensor<float> &x, float lo, float hi, uint32_t al) {
    // x outside one side only: sum of the negative and positive clamps is
    // that side's signed delta, with the same x+(-y) orientation as baseline.
    Adds(dst, x, -hi, al);
    Maxs(dst, dst, 0.0f, al);
    Adds(tmp, x, -lo, al);
    Mins(tmp, tmp, 0.0f, al);
    Add(dst, dst, tmp, al);
    Mul(dst, dst, dst, al);
}
