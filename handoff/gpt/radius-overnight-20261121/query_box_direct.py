"""Bounded grouping + packed-candidate operation count, not NPU performance.
Keep query_box.py beside this file. No tensor reorder or GM temporary pages.
"""
import sys
import numpy as np
import query_box as q

def direct(y,width,begin,end):
    v=y[begin:end]
    anchor=v.min(axis=0)
    extent=v.max(axis=0)-anchor
    # 4x4 or 4x4x4 direct cells. One reciprocal per axis, no arbitrary hash.
    scale=(1/np.maximum(extent*np.float32(.25),np.float32(width))).astype(np.float32)
    key=np.clip(((v-anchor)*scale).astype(np.int32),0,3)
    cid=key[:,0]|(key[:,1]<<2)
    if v.shape[1]==3:cid|=key[:,2]<<4
    nbin=4**v.shape[1]
    # Each point inserted once into the owning UB linked-list-equivalent.
    head=np.full(nbin,-1,np.int16)
    nxt=np.empty(end-begin,np.int16)
    for i,k in enumerate(cid):
        nxt[i]=head[k]
        head[k]=i
    for h in head:
        g=[]
        while h>=0:
            g.append(begin+int(h))
            h=nxt[h]
            if len(g)==64:
                yield np.asarray(g)
                g=[]
        if g:yield np.asarray(g)

def case(x,y,label,box_width,min_live=8):
    rr=np.float32(q.R)*np.float32(q.R)
    ref,base=q.oracle(x,y,rr,pad=True)
    b={"pack_B":0,"pack_events":0,"overpriced":0,"eligible_live":np.zeros(65,np.int64)}
    out,(ng,covered,bounds,ex,aligned,_)=q.work(x,y,rr,q.R*box_width,True,direct,min_live,b)
    assert out.tobytes()==ref.tobytes()
    # 48 B only a common normalization, not measured port throughput.
    # Observed API-only candidate bound has 15/5 D2 or 23/8 D3 vector
    # arithmetic operations; use 3x as a count proxy, not a measured ratio.
    bound=(3*bounds+aligned+b["pack_B"]/48)/base
    gp=int(b["eligible_live"].sum())
    print(f"{label} D{x.shape[1]} Q={q.OWN}: {bound:.3f} normalized work, "
          f"groups={ng} group-tile={gp} live>=8={b['eligible_live'][8:].sum()} "
          f"pack={b['pack_B']/base:.2f}B/base pair, "
          f"pack calls={b['pack_events']} rejected-after-bound={b['overpriced']}")
    return bound

def main():
    g=np.random.default_rng(5151)
    for d,width in ((2,4),(3,6)):
        x=g.uniform(0,1,(8193,d)).astype(np.float32)
        y=g.uniform(0,1,(1024,d)).astype(np.float32)
        for q.OWN in (64,128,256,512):
            case(x,y,"uniform",width)
        retained=x.copy()
        # Put all X in the common query cell: filter should lose, fallback no false reject.
        retained[:]=x*np.float32(.008)+np.float32(.49)
        yy=g.uniform(.49,.50,(1024,d)).astype(np.float32)
        case(retained,yy,"all-inside",width)
        corners=np.array(np.meshgrid(*([[.41,.59]]*d))).reshape(d,-1).T.astype(np.float32)
        yy=np.tile(corners,(1024//len(corners),1))
        case(retained,yy,"box false positive",width)
    print("12 full-output CPU comparisons; no NPU")
if __name__=="__main__":main()
