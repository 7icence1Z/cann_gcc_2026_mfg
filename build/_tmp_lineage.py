
import re,os,difflib
def load(p):
    return open(p,encoding="utf-8",newline="").read().split("\n")
def fmap(L):
    fn=[]
    pat=re.compile(r"^\s*__aicore__[^;{]*?\b(bool|void|for|int|float)\s+(Radius\w+|KernelRadius\w*)")
    for i,l in enumerate(L):
        m=pat.search(l)
        if m: fn.append((i+1,m.group(2)))
        elif re.match(r"^(template|struct|class)\b",l):
            pass
    return fn
nt=open(r"ops/radius/v2564-nettabcap/NOTES.md",encoding="utf-8").read()
print(nt[:1500])
