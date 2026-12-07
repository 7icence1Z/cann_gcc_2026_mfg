static void run_new() {
                    if (spOK && a.ignSame) {
                        if (a.r2 < 1.0e29f) {
                            int32_t pLane[16];
                            for (int32_t ts = 0; ts < nb; ++ts) {
                                const int32_t qi2 = (int32_t)u.qif.GetValue((uint32_t)(q + ts));
                                const float qf = (float)qi2;
                                int32_t lo = 0, hi = real - 1, hit = -1;
                                while (lo <= hi) {
                                    const int32_t mid = (lo + hi) >> 1;
                                    const float pv = u.ppj.GetValue((uint32_t)mid);
                                    if (pv == qf) { hit = mid; break; }
                                    if (pv < qf) { lo = mid + 1; } else { hi = mid - 1; }
                                }
                                pLane[ts] = hit;
                            }
                            SetFlag<HardEvent::V_S>(0);   // 距离链写 dB 结束 → 标量写单 lane
                            WaitFlag<HardEvent::V_S>(0);
                            for (int32_t ts = 0; ts < nb; ++ts) {
                                if (pLane[ts] >= 0) { dB.SetValue((uint32_t)(ts * as + pLane[ts]), 3.0e38f); }
                            }
                            SetFlag<HardEvent::S_V>(0);   // 标量写 dB → CompareScalar 向量读
                            WaitFlag<HardEvent::S_V>(0);
                        } else {
                        for (int32_t ts = 0; ts < nb; ++ts) {
                            const int32_t qi2 = (int32_t)u.qif.GetValue((uint32_t)(q + ts));
                            Adds(tB[ts * as], u.ppj, -(float)(int32_t)qi2, al);
                        }
                        PipeBarrier<PIPE_V>();
                        Mul(tB, tB, tB, (uint32_t)w);
                        PipeBarrier<PIPE_V>();
                        Mins(tB, tB, 1.0f, (uint32_t)w);
                        PipeBarrier<PIPE_V>();
                        Adds(tB, tB, -1.0f, (uint32_t)w);
                        PipeBarrier<PIPE_V>();
                        Muls(tB, tB, -1.0e30f, (uint32_t)w);
                        PipeBarrier<PIPE_V>();
                        Add(dB, dB, tB, (uint32_t)w);
                        PipeBarrier<PIPE_V>();
                        }
                    }
}
