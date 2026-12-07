import io
p=r"build\v2158_dbg2.py"
s=io.open(p,encoding="utf-8").read()
old='''(long long)kk);'),'''
new='''(long long)kk);\\n    // ===== [v2136 \\u00b7'),'''
assert s.count(old)==1
s=s.replace(old,new)
io.open(p,"w",encoding="utf-8",newline="\n").write(s)
print("ok")
