import io,os,hashlib
base='ops/radius/v2032-csr-sortpool/'
tot=0
for f in ['op_kernel/radius.cpp','op_host/radius.cpp','op_kernel/radius_tiling.h','op_kernel/tiling_key_radius.h','NOTES.md']:
    b=open(base+f,'rb').read()
    crlf=b.count(b'\r\n')
    if f!='NOTES.md': tot+=len(b)
    print('%-32s %8d crlf=%d' % (f,len(b),crlf))
print('4-file total', tot, ' = %.1f KB' % (tot/1024.0))
n=io.open(base+'NOTES.md',encoding='utf-8',newline='').read()
print('sid line:', [l for l in n.split('\n') if 'sid =' in l or 'sid=' in l][:2])
print('ctl chars:', [hex(ord(c)) for c in n if ord(c)<0x20 and c not in '\n\t'])
