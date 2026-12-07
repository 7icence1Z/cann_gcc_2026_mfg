import io, re, sys
p = r"D:\cann_gcc_2026_mfg\build\cb01\cliff2\REPORT.md"
b = open(p, "rb").read()
t = b.decode("utf-8")
print("bytes", len(b), "lines", t.count("\n"), "CRLF", b.count(b"\r\n"), "bare CR", b.count(b"\r"))
ctrl = [c for c in t if ord(c) < 0x20 and c not in "\n\t"]
print("ctrl", len(ctrl))
for bad in ["833", "814", "919 ", "≈423", "≈292", "≈151", "3.87×", "2.01×", "1.78×", "1.73×", "1.30×", "1.27×", "800 → 340", "−459", "1232", "1324", "311–403"]:
    n = t.count(bad)
    if n:
        print("STILL PRESENT:", repr(bad), n)
# arithmetic check
print("check 354+25+29+280+51+112+7 =", 354+25+29+280+51+112+7)
print("fixed 858 - 449 =", 858-449)
for tot in (944, 1288, 839, 448):
    print(tot, "->", round(585.741*tot/1635, 1), "us  x", round(585.741/(585.741*tot/1635), 2))
print("residual 1635-1393 =", 1635-1393)
print("C->150 per-cand:", round(535*150/2048, 1))
