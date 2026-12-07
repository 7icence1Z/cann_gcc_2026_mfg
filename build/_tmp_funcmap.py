
import re,sys
p=r"ops/radius/v2564-nettabcap/op_kernel/radius.cpp"
txt=open(p,encoding="utf-8",newline="").read()
lines=txt.split("\n")
pats=[
 r"^\s*(?:template\s*<[^>]*>\s*)?(?:__attribute__\(\(noinline\)\)\s*)?bool\s+(Radius\w+)\s*\("  ,
 r"^\s*(?:template\s*<[^>]*>\s*)?(?:__attribute__\(\(noinline\)\)\s*)?void\s+(Radius\w+)\s*\(",
 r"^\s*(?:template\s*<[^>]*>\s*)?(?:__attribute__\(\(noinline\)\)\s*)?(struct|class)\s+(Radius\w+)",
]
for i,l in enumerate(lines):
    m=re.match(r"^\s*(?:template\s*<[^>]*>\s*)?(?:__attribute__\(\(noinline\)\)\s*)?(bool|void|int32_t|struct|class)\s+(Radius\w+)\s*[\(<{:]",l)
    if m:
        print(i+1, m.group(1), m.group(2))
