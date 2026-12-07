import pathlib
p = pathlib.Path(r"D:\cann_gcc_2026_mfg\build\ustax\REPORT.md")
s = p.read_text(encoding="utf-8")
s = s.replace("这条只登记、不主张。\n\n\n---\n", "这条只登记、不主张。\n\n---\n")
p.write_bytes(s.encode("utf-8"))
