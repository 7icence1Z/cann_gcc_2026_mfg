"""FP16 D2 one-offset-table isolated inputs; no NPU execution."""
import argparse
import json
from pathlib import Path
import numpy as np

def cases():
    for n,m,k,bn,by in [(2048,20,32,20,2),(1024,20,32,20,2),
                         (2048,800,64,40,1),(2048,3000,64,40,1)]:
        for dense in (False,True):
            x=np.zeros((n,2),'<f2')
            y=np.full((m,2),0 if dense else 3,'<f2')
            out=np.full((2,m,k),-1,'<i8')
            if dense:
                out[0]=np.arange(m,dtype='<i8')[:,None]
                out[1]=np.arange(k,dtype='<i8')[None,:]
            px=np.array([0,n],'<i8')
            py=np.array([0,m//2,m] if by==2 else [0,m],'<i8')
            name=f'n{n}-m{m}-k{k}-'+('full' if dense else 'empty')
            meta=dict(N=n,M=m,K=k,bn=bn,D=2,bx=1,by=by,dtype='f16',radius=1.,ignore_same=False)
            yield name,(x,y,out.reshape(2,-1),px,py),meta

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path,required=True)
    root=p.parse_args().out
    for name,data,meta in cases():
        z=root/name
        z.mkdir(parents=True,exist_ok=True)
        for f,a in zip(('x.bin','y.bin','ref.bin','ptrx.bin','ptry.bin'),data):
            a.tofile(z/f)
        (z/'r.txt').write_text('1.0\n')
        (z/'params.json').write_text(json.dumps(meta,indent=2)+'\n')
        print(name,meta['bn'],meta['by'],int((data[2][1]>=0).sum()))
