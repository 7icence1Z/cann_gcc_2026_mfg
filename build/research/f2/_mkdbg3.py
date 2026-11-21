import io
p = r"build\research\f2\_dbg_radius.cpp"
s = io.open(p, encoding="utf-8", newline="").read()
start = s.index("            if (q < 3) {\n                fprintf(stderr, \"DBG-q")
end = s.index("            }\n", s.index("mkw.GetValue(wo0 + 2u)", start)) + len("            }\n")
blk = """            if (q < 3) {
                fprintf(stderr, "DBG-q q=%lld qc=%lld lo=%lld | s=%lld,%lld,%lld l=%lld,%lld,%lld | j0@[s0]=%lld j0@[s1]=%lld j0@[s2]=%lld\\n",
                        (long long)q, (long long)qc, (long long)lo,
                        (long long)s0, (long long)s1, (long long)s2,
                        (long long)l0, (long long)l1, (long long)l2,
                        (long long)jid.GetValue((uint32_t)s0),
                        (long long)jid.GetValue((uint32_t)s1),
                        (long long)jid.GetValue((uint32_t)s2));
                const uint32_t wos[3] = {wo0, wo1, wo2};
                const int64_t  ls3[3] = {l0, l1, l2};
                const int64_t  ss3[3] = {s0, s1, s2};
                for (int64_t rr = 0; rr < 3; ++rr) {
                    int64_t wb = 0, bt = 0, got = 0;
                    fprintf(stderr, "DBG-run q=%lld r=%lld l=%lld j:", (long long)q, (long long)rr, (long long)ls3[rr]);
                    for (;;) {
                        const int64_t lane = RadiusF2Next(mkw, wos[rr], ls3[rr], lsb, wb, bt);
                        if (lane >= ls3[rr] || got >= 6) { break; }
                        fprintf(stderr, " %lld", (long long)jid.GetValue((uint32_t)(ss3[rr] + lane)));
                        ++got;
                    }
                    fprintf(stderr, "  (%lld hits shown)\\n", (long long)got);
                }
            }
"""
s = s[:start] + blk + s[end:]
io.open(p, "w", encoding="utf-8", newline="").write(s)
print("ok")
