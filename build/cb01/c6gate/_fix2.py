import io, sys
sys.stdout.reconfigure(encoding="utf-8")
p = r"build/cb01/c6gate/cov.py"
s = io.open(p, encoding="utf-8", newline="").read()
s = s.replace("""    (963, ': (int64_t)GrdChunk<DD>::NB;', '    for (int gz = 0; gz < 24; ++gz) { G_cur[gz] = 0; }'),""",
"""    (963, ': (int64_t)GrdChunk<DD>::NB;', '    for (int gz = 0; gz < 24; ++gz) { G_cur[gz] = 0; }'
     ' std::fprintf(stderr, "[C6G] enter qs0=%lld qs1=%lld k=%lld r=%d\\\\n", (long long)qs0,'
     ' (long long)qs1, (long long)a.k, (int)(a.r > 0.0f));'),""")
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("ok")
