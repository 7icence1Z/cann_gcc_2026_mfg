import io
for p in [r"build/cb01/root/WHYNOT15.md"]:
    raw=open(p,"rb").read()
    t=io.open(p,encoding="utf-8",newline="").read()
    ctrl=[c for c in t if ord(c)<0x20 and c not in "\n\t"]
    print(p, len(raw),"B", t.count("\n"),"lines", "CRLF=",raw.count(b"\r\n"), "ctrl=",len(ctrl), "star4=", t.count("****"))
