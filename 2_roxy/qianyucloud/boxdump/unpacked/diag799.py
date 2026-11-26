
import struct
M,K,N,D = 6000,64,20000,2
def i64(p):
    b=open(p,'rb').read(); return list(struct.unpack('<%dq'%(len(b)//8), b))
def f32(p,dtype='fp32'):
    b=open(p,'rb').read()
    if dtype=='fp16':
        import numpy as np
        return np.frombuffer(b,dtype=np.float16).astype(np.float32).tolist()
    return list(struct.unpack('<%df'%(len(b)//4), b))
got=i64('/root/got.bin'); ref=i64('/root/ref.bin')
print('n_got',len(got),'n_ref',len(ref))
x=f32('/root/rb/bins/ab24_c4_fp32_20000_6000_64_2/x.bin'); y=f32('/root/rb/bins/ab24_c4_fp32_20000_6000_64_2/y.bin')
print('x',len(x),'y',len(y),'D',D)
bad=[i for i in range(min(len(got),len(ref))) if got[i]!=ref[i]]
print('mismatch',len(bad))
rows={}
for i in bad:
    rows.setdefault(i//K,[]).append((i%K, got[i], ref[i]))
def dist(slotval, row):
    if slotval<0 or slotval>=N: return None
    s=0.0
    for d in range(D):
        t=x[slotval*D+d]-y[row*D+d]; s+=t*t
    return s
for r in sorted(rows):
    print('--- row', r, 'bad slots', [s for s,_,_ in rows[r]])
    for s,g,w in rows[r]:
        print('    slot',s,'got',g,'want',w,'| d2(got)',dist(g,r),'d2(want)',dist(w,r))
    # 该行完整 want 序列的最后几个，看是不是尾部
    base=r*K
    print('    want row tail', ref[base+K-3:base+K], ' got row tail', got[base+K-3:base+K])

