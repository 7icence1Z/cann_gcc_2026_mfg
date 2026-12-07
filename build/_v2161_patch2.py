import io
p = r"build/v2161_verify.py"
s = io.open(p, encoding="utf-8").read()
s = s.replace("`nb*kk8 <= 1024`", "`TbB*kk8 <= 1024`")
s = s.replace("'   hh*as        hh∈[0,8), as=256      ⇒ 全部 %8==0 OK'", "'   hh*as        hh∈[0,4), as=256      ⇒ 全部 %8==0 OK'")
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("ok")
