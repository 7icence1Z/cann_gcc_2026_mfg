import io,sys
p=r"D:\cann_gcc_2026_mfg\FACTS.md"
b=open(p,"rb").read()
print("bytes",len(b),"crlf",b.count(b"\r\n"),"bare_cr",b.count(b"\r")-b.count(b"\r\n"))
try:
    t=b.decode("utf-8")
    print("utf8 OK, chars",len(t))
except UnicodeDecodeError as e:
    print("UTF8 DECODE FAIL",e); sys.exit(1)
lines=t.split("\n")
print("lines",len(lines))
ctrl=[c for c in t if ord(c)<0x20 and c not in "\n\t"]
print("ctrl_chars",len(ctrl))
print("--- last 25 lines ---")
for i,l in enumerate(lines[-25:],start=len(lines)-24):
    print(i,"|",l[:160])
