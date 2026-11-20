import io,os,shutil,re,hashlib
SRC='ops/radius/v373-ntab'
for tag,nb in (('v381-nb512',512),('v381-nb1024',1024)):
    dst='ops/radius/'+tag
    if os.path.isdir(dst): shutil.rmtree(dst)
    shutil.copytree(SRC,dst)
    p=dst+'/op_kernel/radius.cpp'
    s=io.open(p,encoding='utf-8',newline='').read()
    old='enum { NB = 2048 };'
    assert s.count(old)==1, ('count',s.count(old))
    s=s.replace(old,'enum { NB = %d };'%nb)
    io.open(p,'w',encoding='utf-8',newline='').write(s)
    # NOTES.md: ???????????? sid???????
    io.open(dst+'/NOTES.md','w',encoding='utf-8',newline='').write(
        '# %s ?? NB=%d??? O(NB) ????\n\n'%(tag,nb)
        +'?????`op_kernel/radius.cpp` ? `enum { NB = 2048 };` -> `%d`?\n'%nb
        +'????? sid?\n')
    h=hashlib.md5(open(p,'rb').read()).hexdigest().upper()
    print(tag,'kernel',os.path.getsize(p),'B md5',h)
