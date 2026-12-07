import io
p=r"build\v2158_dbg.py"
s=io.open(p,encoding="utf-8").read()
s=s.replace("(long long)a.m,(int)entryFull);","(long long)a.m,1);")
io.open(p,"w",encoding="utf-8",newline="\n").write(s)
print("patched")
