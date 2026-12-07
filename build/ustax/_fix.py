import pathlib, re
q = pathlib.Path(r"D:\cann_gcc_2026_mfg\build\ustax\_w6.py")
s = q.read_text(encoding="utf-8")
s = s.replace('唯一"有税、贡献≈0"的项', '唯一「有税、贡献≈0」的项')
s = s.replace('不是"把税退掉了"', '不是「把税退掉了」')
q.write_bytes(s.encode("utf-8"))
print("patched")
