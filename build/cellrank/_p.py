import io
p = r"D:\cann_gcc_2026_mfg\build\cellrank\gen_report.py"
s = io.open(p, encoding="utf-8").read()
for k in ("single_seed0", "broad_seed0", "cal_seed0"):
    s = s.replace('a2["%s"]' % k, 'A2S["%s"]' % k)
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("a2 seed refs left:", s.count('a2["single_seed0"]') + s.count('a2["broad_seed0"]') + s.count('a2["cal_seed0"]'))
