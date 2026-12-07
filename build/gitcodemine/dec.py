import base64, io, sys, os

B64 = open(r"D:\cann_gcc_2026_mfg\build\gitcodemine\readme.b64", "r", encoding="utf-8").read().strip()
raw = base64.b64decode(B64)
txt = raw.decode("utf-8")
open(r"D:\cann_gcc_2026_mfg\build\gitcodemine\radius_readme.txt", "w", encoding="utf-8", newline="\n").write(txt)
print("bytes", len(raw), "chars", len(txt))
