import io
p = r"build\v414_faith\_v414_run.sh"
s = io.open(p, encoding="utf-8", newline="").read()
if "data_mb" not in s:
    s = s.replace('for cfg in "c4 r0002" "c4 r0020" "c5 r0002" "c5 r0020"; do',
                  'for cfg in "c4 r0002" "c4 r0020" "c5 r0002" "c5 r0020" "mb r0020"; do')
    s = s.replace('# _v414_run.sh — compile the aclnn driver and run the 4 A/B cells.',
                  '# _v414_run.sh — compile the aclnn driver and run the 5 A/B cells\n# (4 single-batch + 1 multi-batch mb, bad=-1 = cross-arm hash only).')
    io.open(p, "w", encoding="utf-8", newline="").write(s)
print("run.sh cells ->", s.count("for cfg"))
