import io
p = "build/v2161_verify.py"
s = io.open(p, encoding="utf-8").read()
s = s.replace("    s = open(PKG_NEW + r'/op_kernel/radius.cpp', encoding='utf-8').read()",
              "    s = open(os.path.join(ROOT, 'ops', 'radius', PKG_NEW, 'op_kernel', 'radius.cpp'),\n             encoding='utf-8').read()")
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("ok")
