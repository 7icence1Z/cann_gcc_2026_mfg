import io,os
p=r"build\v2158_verify.py"
s=io.open(p,encoding="utf-8").read()
old="""    bad += align_audit(adds, io.open(os.path.join(PKG_NEW, 'op_kernel/radius.cpp'),
                                      encoding='utf-8').read())"""
new="""    bad += align_audit(adds, io.open(kp, encoding='utf-8').read())"""
assert s.count(old)==1
s=s.replace(old,new)
io.open(p,"w",encoding="utf-8",newline="\n").write(s)
print("ok")
