import io, sys, os, hashlib, re
sys.stdout.reconfigure(encoding='utf-8')
ROOT='.'
PKG='ops/radius/v1982-all8-record'
BASE='ops/radius/v1942-cells-novs'
def md5(p):
    h=hashlib.md5()
    with open(p,'rb') as f: h.update(f.read())
    return h.hexdigest().upper()
out=[]
files=['op_kernel/radius.cpp','op_host/radius.cpp','op_kernel/radius_tiling.h','op_kernel/tiling_key_radius.h']
tot=0
for f in files:
    p=os.path.join(PKG,f); b=os.path.join(BASE,f)
    sz=os.path.getsize(p); tot+=sz
    raw=open(p,'rb').read()
    crlf=raw.count(b'\r\n'); cr=raw.count(b'\r')-crlf
    out.append('%-30s %7d B  md5=%s  CRLF=%d CR=%d  base_md5=%s %s' % (
        f, sz, md5(p), crlf, cr, md5(b), 'SAME' if md5(p)==md5(b) else 'DIFF'))
out.append('TOTAL 4 files = %d B (limit 390000) -> %s' % (tot,'OK' if tot<390000 else 'OVER'))
out.append('')
out.append('all files in package: %d' % sum(len(fs) for _,_,fs in os.walk(PKG)))
# diff summary base vs new
import difflib
A=io.open(os.path.join(BASE,'op_kernel/radius.cpp'),encoding='utf-8',newline='').read().split('\n')
B=io.open(os.path.join(PKG,'op_kernel/radius.cpp'),encoding='utf-8',newline='').read().split('\n')
out.append('base lines=%d new lines=%d' % (len(A),len(B)))
sm=difflib.SequenceMatcher(None,A,B,autojunk=False)
for tag,i1,i2,j1,j2 in sm.get_opcodes():
    if tag=='equal': continue
    out.append('%-8s base[%d:%d] new[%d:%d]  (%d -> %d lines)' % (tag,i1+1,i2,j1+1,j2,j2-j1,i2-i1))
io.open('build/v1982_all8/_verify.txt','w',encoding='utf-8',newline='\n').write('\n'.join(out))
print('\n'.join(out[:6]))
