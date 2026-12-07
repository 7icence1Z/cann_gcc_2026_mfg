import io
p=r"build\v2158_verify.py"
s=io.open(p,encoding="utf-8").read()
old="""        if not any(v in t for v in VW):
            continue
        n += 1
        rec = ALIGN_OK.get(t)"""
new="""        if not any(v in t for v in VW):
            continue
        n += 1
        t = t.split('//')[0].rstrip()          # 去掉行尾注释再查表
        rec = ALIGN_OK.get(t)"""
assert s.count(old)==1
s=s.replace(old,new)
io.open(p,"w",encoding="utf-8",newline="\n").write(s)
print("ok")
