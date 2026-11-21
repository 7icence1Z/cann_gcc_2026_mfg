#if !NRC_GM_PLANE
            if (DD == 2 && !FP16) {
                if (qboxReady) {
                    LocalTensor<float> p0(TPosition::VECCALC, wEnd, (uint32_t)NB);
                    LocalTensor<float> p1(TPosition::VECCALC, wEnd + qboxBytes, (uint32_t)NB);
                    LocalTensor<int32_t> pj(TPosition::VECCALC, wEnd + 2u*qboxBytes, (uint32_t)NB);
                    LocalTensor<float> qtmp(TPosition::VECCALC, wEnd + 3u*qboxBytes, (uint32_t)NB);
                    // Next-tile reuse must not alias c0/c1, the compacted
                    // index, the exact hit destination or the burst buffers.
                    for (int b = 0; b < RadiusQBoxBins::Count; ++b) {
                        int live = 0;
                        for (int e = qbox.head[b]; e >= 0; e = qbox.next[e]) {
                            if (qfl.GetValue((uint32_t)e) == 0u) { ++live; }
                        }
                        if (live == 0) { continue; }
                        uint32_t got = nvu, qa = al;
                        bool packed = false;
                        if (live >= 16) {
                            SetFlag<HardEvent::S_V>(0);
                            WaitFlag<HardEvent::S_V>(0);
                            RadiusQBoxAxis(d2, qtmp, c0, qbox.l0[b], qbox.h0[b], al);
                            RadiusQBoxAxis(tt, qtmp, c1, qbox.l1[b], qbox.h1[b], al);
                            Add(d2, d2, tt, al);
                            PipeBarrier<PIPE_V>();
                            CompareScalar(mk8, d2, a.r2, CMPMODE::LE, al);
                            PipeBarrier<PIPE_V>();
                            uint64_t count = 0;
                            auto mask = mk8.ReinterpretCast<uint32_t>();
                            GatherMask(pj, ix.ReinterpretCast<int32_t>(), mask, true, nvu,
                                       {1, 1, 0, 0}, count);
                            PipeBarrier<PIPE_ALL>();
                            if (count == 0u) { continue; }
                            if (count <= nvu) {
                                const uint32_t padded = ((uint32_t)count + 63u) & ~63u;
                                if (padded * 2u <= al) {
                                    // Fill before pack so even masked-out
                                    // tail lanes do not read unspecified UB.
                                    Duplicate(p0, GRID_FAR, padded);
                                    Duplicate(p1, GRID_FAR, padded);
                                    PipeBarrier<PIPE_V>();
                                    uint64_t ca = 0, cb = 0;
                                    auto ip0 = p0.ReinterpretCast<int32_t>();
                                    auto ip1 = p1.ReinterpretCast<int32_t>();
                                    auto ic0 = c0.ReinterpretCast<int32_t>();
                                    auto ic1 = c1.ReinterpretCast<int32_t>();
                                    GatherMask(ip0, ic0, mask, true, nvu, {1, 1, 0, 0}, ca);
                                    PipeBarrier<PIPE_V>();
                                    GatherMask(ip1, ic1, mask, true, nvu, {1, 1, 0, 0}, cb);
                                    PipeBarrier<PIPE_ALL>();
                                    if (ca == count && cb == count) {
                                        got = (uint32_t)count;
                                        qa = padded;
                                        packed = true;
                                    }
                                }
                            }
                        }
                        for (int64_t q = qbox.head[b]; q >= 0; q = qbox.next[q]) {
                            if (qfl.GetValue((uint32_t)q) != 0u) { continue; }
                            if (packed) {
                                RadiusQBoxScanOne(a, sk, qy0, qy1, qct, qfl, d2, tt, sel, mk8, p0, p1,
                                                  pj, q, qbase, nbase, got, qa, kk, remain, a0, b0, a1, b1);
                            } else {
                                auto ij = ix.ReinterpretCast<int32_t>();
                                RadiusQBoxScanOne(a, sk, qy0, qy1, qct, qfl, d2, tt, sel, mk8, c0, c1,
                                                  ij, q, qbase, nbase, nvu, al, kk, remain, a0, b0, a1, b1);
                            }
                        }
                    }
                }
            }
#endif
