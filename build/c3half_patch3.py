import io,sys,hashlib
P=r"ops\radius\v2373-c3fma\op_kernel\radius.cpp"
s=io.open(P,"r",encoding="utf-8",newline="").read()
O="    const bool fmaW = !segGate;\n"
N=("    const bool fmaW = (!segGate) && (DD == 2);\n"
   "    //   [v2373-c3fma] D=3 一并关掉：`RadiusExactHit` 的 fp32 复算式只覆盖 (x,y) 两维（D=3 需 dz），\n"
   "    //   而本包的目标格 c3 是 D=2；D=3（c1/c5/c7）保持**逐字节原链**，零暴露。\n")
assert s.count(O)==1, s.count(O)
s=s.replace(O,N)
io.open(P,"w",encoding="utf-8",newline="\n").write(s)
c=io.open(P,"r",encoding="utf-8",newline="").read()
assert "\r\n" not in c and "\ufeff" not in c
print("OK bytes=%d lines=%d md5=%s"%(len(c.encode()),c.count("\n")+1,hashlib.md5(c.encode()).hexdigest()))
