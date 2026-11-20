import io
for name in ("builtin_run1","builtin_run2","io_run1","io_run2","_lit_v115","_lit_v192"):
    p="build/prep192/%s.txt"%name
    d=open(p,"rb").read()
    t=d.decode("utf-16") if d[:2] in (b"\xff\xfe",b"\xfe\xff") else d.decode("utf-8","replace")
    open(p,"w",encoding="utf-8",newline="\n").write(t)
    print(name,"ok",len(t))
