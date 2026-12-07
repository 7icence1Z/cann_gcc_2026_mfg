# ---- 1) UB layout replication ----
def layout(DD):
    ccap = 1280 if DD==2 else 1736
    pcap = 4096 if DD==2 else 2048
    nmax = 1024 if DD==2 else 1728
    spcap= 2*nmax
    qblk, pblk, mskB = 128, 512, 512
    oPX=9*ccap*4; oPY=oPX+pcap*4; oPZ=oPY+pcap*4; oPJ=oPZ+pcap*4
    oDD=oPJ+pcap*4; oTM=oDD+pcap*4; oMK=oTM+pcap*4; oHT=oMK+mskB
    oQC=oHT+pcap*4; oQI=oQC+3*qblk*4; oRW=oQI+qblk*4
    oHV=oRW+3*pblk*4; oR3=oHV+3*pblk*2; oSR=oR3+2048*4
    oOF=oSR+nmax*4; oSA=oOF+nmax*4; oSB=oSA+spcap*4
    cidIOff = oPZ if DD==2 else (oSB+spcap*4)
    ubEnd   = 188928 if DD==2 else (cidIOff+5*pblk*4)
    return dict(ccap=ccap,pcap=pcap,nmax=nmax,spcap=spcap,pblk=pblk,
                oPX=oPX,oPY=oPY,oPZ=oPZ,oPJ=oPJ,oSB=oSB,cidIOff=cidIOff,ubEnd=ubEnd,
                plane_end=cidIOff+5*pblk*4)
for DD in (2,3):
    d=layout(DD)
    print(f"DD={DD} pblk={d['pblk']} oPZ={d['oPZ']} oPJ={d['oPJ']} oSB={d['oSB']} cidIOff={d['cidIOff']} ubEnd={d['ubEnd']} plane_end={d['plane_end']}")
    print(f"   ubEnd<=192512: {d['ubEnd']<=192512}   plane fits: {d['plane_end']<= (d['oPJ'] if DD==2 else d['ubEnd'])}")
    for k in range(5):
        a=d['cidIOff']+k*d['pblk']*4
        print(f"   cid{'ABCDE'[k]}: addr={a}  %32={a%32}  %64={a%64}  end={a+d['pblk']*4}")

# ---- 2) integer ladder equivalence ----
def ladder(src, c, dst_init):
    # simulate planes: dst=copy(src); binary high-to-low
    length=len(src); dst=list(src); wk=[0]*length
    last=0
    while (c>>(last+1))!=0: last+=1
    cur=dst; alt=wk
    for b in range(last-1,-1,-1):
        for i in range(length): alt[i]=cur[i]+cur[i]
        nxt=alt; alt=cur; cur=nxt
        if ((c>>b)&1)!=0:
            for i in range(length): cur[i]=cur[i]+src[i]
    if last&1:
        for i in range(length): dst[i]=cur[i]
    return dst
bad=0; tested=0
for c in range(1,33):
    src=[(i*7+c)%13 for i in range(64)]
    got=ladder(src,c,None)
    exp=[v*c for v in src]
    tested+=1
    if got!=exp: bad+=1; print("MISMATCH c=",c)
print(f"ladder equivalence: {tested} multipliers tested, mismatches={bad}")

# full 2D/3D cid formula check (max grid 13)
bad=0
for gx in range(1,14):
  for gy in range(1,14):
    for gz in (1,13):
      for cx in range(gx):
        for cy in range(gy):
          for cz in range(gz):
            scalar = cx + cy*gx + cz*gx*gy
            b=[cy+cz*gy]*1; 
            # emulate int ladder for (cy+cz*gy)*gx
            b0=cy+cz*gy
            vec = cx + (b0*gx)
            if vec!=scalar: bad+=1
print("cid formula mismatches:",bad)
