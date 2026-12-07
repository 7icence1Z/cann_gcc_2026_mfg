from pathlib import Path
import re, shutil, hashlib, importlib.util, subprocess, json, itertools, sys
import numpy as np
sys.stdout.reconfigure(encoding='utf-8')
R=Path(__file__).resolve().parents[1]; base=R/'ops/radius/v2624-mb-full'; dest=R/'ops/radius/v2625-batch-contract'; O=R/'build/v2625_checks'
assert not dest.exists(), 'new package must not exist'
shutil.copytree(base,dest); O.mkdir(exist_ok=False)
p=dest/'op_kernel/radius.cpp'; s=p.read_text(encoding='utf-8')
start=s.index('    // [v202] 剔除基准', s.index('__aicore__ inline void RadiusScanQuery'))
end=s.index('\n}\n',start)
s=s[:start]+'''    (void)yb; (void)probe; (void)xbe; (void)n; (void)bhead;
    const int64_t slot = i * k;
    int64_t cnt = 0;
    if (r > 0.0f) {
        for (int64_t j = xb; j < xe && cnt < k; ++j) {
            if (ignSame && j == i) { continue; }
            if (RadiusDist2<DD, FP16>(xbase, j, y0, y1, y2) <= r2) {
                RadiusPut(o0, o1, slot + cnt, i, j, a0, b0, a1, b1);
                ++cnt;
            }
        }
    }
    for (int64_t c = cnt; c < k; ++c) {
        RadiusPut(o0, o1, slot + c, -1, -1, a0, b0, a1, b1);
    }'''+s[end:]
start=s.index('        // [v12] golden',s.index('__aicore__ inline void RadiusRunRange'))
end=s.index('        if (DD == 0)',start)
s=s[:start]+'''        const int64_t yb = (a.by > 0) ? a.py[b] : 0;
        int64_t xb = 0, xe = 0, xbe = 0;
        if (b < a.bx) {
            xb = a.px[b];
            xe = a.px[b + 1];
            xbe = xe;
        }
'''+s[end:]
start=s.index('        if (a.seg && a.closedWin)')
end=s.index('        RadiusScanQuery<DD, FP16>',start)
s=s[:start]+s[end:]
start=s.index('        // [v84] 平台实测',s.index('inline void SetTiling'))
end=s.index('        args_.ignSame =',start)
s=s[:start]+'''        // v2625: batch membership is input semantics, never a shape/dtype gate.
        args_.seg = true;
        args_.closedWin = true;
        args_.probe = false;
        args_.bhead = false;
'''+s[end:]
p.write_bytes(s.encode('utf-8'))
files=['op_host/radius.cpp','op_kernel/radius.cpp','op_kernel/radius_tiling.h','op_kernel/tiling_key_radius.h']
meta={f:{'bytes':len((dest/f).read_bytes()),'md5':hashlib.md5((dest/f).read_bytes()).hexdigest()} for f in files}
for f in files:
 data=(dest/f).read_bytes(); assert b'\r\n' not in data and not data.startswith(b'\xef\xbb\xbf')
assert sum(x['bytes'] for x in meta.values())<390000
assert 'small2d' not in s and 'const bool v313' not in s
sp=importlib.util.spec_from_file_location('hs',R/'tools/radius_hostsim.py');hs=importlib.util.module_from_spec(sp);sp.loader.exec_module(hs)
core=hs.extract_core(str(p))
drv=hs.DRIVER[:hs.DRIVER.index('int main(')].replace('__SEG_ASSIGN__','').replace('__QBLK_ASSIGN__','').replace('__G_CAPR__','1000').replace('__G_SEG__','1').replace('__G_POLICY__','0')
a=drv.index('        // G_SEG=1');b=drv.index('        a.x = xp;',a)
drv=drv[:a]+'''        a.bx=c.px.size()-1; a.by=c.py.size()-1; a.n=c.N; a.d=c.D;
        a.q0=c.M*bid/bn; a.q1=c.M*(bid+1)/bn;
        a.r=c.r; a.r2=c.r>0 ? c.r*c.r : 0; a.ignSame=c.ign;
        a.seg=true; a.closedWin=true; a.probe=false; a.bhead=false;
'''+drv[b:]
tu=O/'core.cpp';exe=O/'core.exe';tu.write_bytes((hs.PRELUDE+hs.HELPER+hs.HALF_REF+core+drv+hs.IO_MAIN).encode())
subprocess.run([r'C:\mingw64\bin\g++.exe','-O2','-std=c++17','-w',str(tu),'-o',str(exe)],check=True)
rng=np.random.default_rng(2625); count=0
for dt,d,k,bx,by,r,ign,bn in itertools.product(['f32','f16'],[2,3],[1,3,8,17,64],[1,3],[1,4],[0.,.75,2.],[False,True],[1,40]):
 n,m=13,9; typ=np.float16 if dt=='f16' else np.float32
 x=(rng.integers(-2,3,(n,d))/2).astype(typ);y=(rng.integers(-2,3,(m,d))/2).astype(typ);y[0]=x[0]
 px=np.linspace(0,n,bx+1,dtype=np.int64);py=np.linspace(0,m,by+1,dtype=np.int64)
 if bx==3:px[1]=px[2]
 case=O/'case.txt';out=O/'out.txt'
 case.write_bytes((f'{n} {m} {d} {k} {int(ign)} {dt} {r} {bx} {by}\n'+' '.join(map(str,px))+'\n'+' '.join(map(str,py))+'\n'+x.tobytes().hex()+'\n'+y.tobytes().hex()+'\n').encode())
 exp=np.full((2,m*k),-1,dtype=np.int64)
 for i in range(m):
  b=int(np.searchsorted(py,i,side='right')-1)
  if r<=0 or b>=bx:continue
  dx=x.astype(np.float32)-y[i].astype(np.float32);dist=dx[:,0]*dx[:,0]+dx[:,1]*dx[:,1]
  if d==3:dist=dist+dx[:,2]*dx[:,2]
  hit=[j for j in range(int(px[b]),int(px[b+1])) if dist[j]<=r*r and not(ign and i==j)][:k]
  exp[0,i*k:i*k+len(hit)]=i;exp[1,i*k:i*k+len(hit)]=hit
 subprocess.run([str(exe),str(case),str(out),str(bn)],check=True,stdout=subprocess.DEVNULL)
 got=np.fromstring(out.read_text(),sep=' ',dtype=np.int64)[1:]
 assert np.array_equal(got,exp.ravel()),(dt,d,k,bx,by,r,ign,bn)
 count+=1
summary={'cases':count,'result':'PASS','kind':'CPU core only; exact batch oracle; bn 1/40; not device entry validation','files':meta}
(O/'results.json').write_bytes(json.dumps(summary,indent=2).encode());print(json.dumps(summary,indent=2))
(dest/'NOTES.md').write_bytes(('''# v2625-batch-contract — 三处语义修复合包

血统：v2624-mb-full。只修改kernel，host与两头文件保持原字节。
唯一机制：所有输入按同一批内升序first-K规则，取消shape/dtype决定邻居成员。
1. SetTiling：seg/closedWin固定启用；probe/bhead固定关闭，移除small2d门。
2. RadiusRunRange：严格读取px[b]、px[b+1]；b>=bx为空窗；不钳末批；空批不借点。
3. RadiusScanQuery：只扫[xb,xe)，r>0，j==i剔除；填(-1,-1)。删除全数组头及跨批补尾。
输出所有权、缓存行接缝分区未改。workspace=0、四文件<390KB。

预登记：15点提交级Pass为通过；任一公开WA或提交级WA均不晋升。
公开c2历史闭窗版曾WA，本包仍提交完整闭窗规则以裁决同一实现；不靠签名恢复跨批。
验证：'''+str(count)+'''例CPU core严格题面oracle逐元素PASS；不是设备/完整入口验证。

sid：未发。
''').encode())
