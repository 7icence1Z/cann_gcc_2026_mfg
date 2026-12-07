from pathlib import Path
import hashlib, importlib.util, subprocess, json, itertools, sys, difflib
import numpy as np
sys.stdout.reconfigure(encoding='utf-8'); sys.dont_write_bytecode=True
R=Path(__file__).resolve().parents[1]
base=R/'ops/radius/v2625-batch-contract'; dest=R/'ops/radius/v2627-single-full'; O=R/'build/v2627_checks'
assert not dest.exists() and not O.exists(), 'Refuse existing output paths'
files=['op_host/radius.cpp','op_kernel/radius.cpp','op_kernel/radius_tiling.h','op_kernel/tiling_key_radius.h']
original={f:(base/f).read_bytes() for f in files};s=original['op_kernel/radius.cpp'].decode('utf8')
old='''        if (b < a.bx) {
            xb = a.px[b];
            xe = a.px[b + 1];
            xbe = xe;
        }
'''
new='''        if (a.bx == 1 && a.by == 1) {
            xb = 0;
            xe = a.n;
            xbe = xe;
        } else if (b < a.bx) {
            xb = a.px[b];
            xe = a.px[b + 1];
            xbe = xe;
        }
'''
assert s.count(old)==1
changed=s.replace(old,new,1)
assert changed.replace(new,old,1)==s
O.mkdir(parents=True,exist_ok=False)
for f in files:
 p=dest/f;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(changed.encode('utf8') if f=='op_kernel/radius.cpp' else original[f])
meta={}
for f in files:
 b=(dest/f).read_bytes();assert b'\r\n' not in b and not b.startswith(b'\xef\xbb\xbf')
 meta[f]={'bytes':len(b),'md5':hashlib.md5(b).hexdigest(),'sha256':hashlib.sha256(b).hexdigest(),'same_as_v2625':b==original[f]}
assert all(meta[f]['same_as_v2625'] for f in files if f!='op_kernel/radius.cpp')
assert sum(v['bytes'] for v in meta.values())<390000
(O/'kernel.diff').write_bytes(('\n'.join(difflib.unified_diff(s.splitlines(),changed.splitlines(),fromfile='v2625-batch-contract/op_kernel/radius.cpp',tofile='v2627-single-full/op_kernel/radius.cpp',lineterm=''))+'\n').encode())
sp=importlib.util.spec_from_file_location('hs',R/'tools/radius_hostsim.py');hs=importlib.util.module_from_spec(sp);sp.loader.exec_module(hs)
core=hs.extract_core(str(dest/'op_kernel/radius.cpp'))
drv=hs.DRIVER[:hs.DRIVER.index('int main(')].replace('__SEG_ASSIGN__','').replace('__QBLK_ASSIGN__','').replace('__G_CAPR__','1000').replace('__G_SEG__','1').replace('__G_POLICY__','0')
a=drv.index('        // G_SEG=1');b=drv.index('        a.x = xp;',a)
drv=drv[:a]+'''        a.bx=c.px.size()-1; a.by=c.py.size()-1; a.n=c.N; a.d=c.D;
        a.q0=c.M*bid/bn; a.q1=c.M*(bid+1)/bn;
        a.r=c.r; a.r2=c.r>0 ? c.r*c.r : 0; a.ignSame=c.ign;
        a.seg=true; a.closedWin=true; a.probe=false; a.bhead=false;
'''+drv[b:]
tu=O/'core.cpp';exe=O/'core.exe';tu.write_bytes((hs.PRELUDE+hs.HELPER+hs.HALF_REF+core+drv+hs.IO_MAIN).encode())
command=[r'C:\mingw64\bin\g++.exe','-O2','-std=c++17','-w',str(tu),'-o',str(exe)];subprocess.run(command,check=True)
rows=[]
def verify(label,x,y,k,dt,px,py,r,ign,bn):
 typ=np.float16 if dt=='f16' else np.float32;x=np.asarray(x,dtype=typ);y=np.asarray(y,dtype=typ)
 n,d=x.shape;m=y.shape[0];bx=len(px)-1;by=len(py)-1
 exp=np.full((2,m*k),-1,dtype=np.int64)
 for i in range(m):
  b=int(np.searchsorted(py,i,side='right')-1)
  if r<=0 or b>=bx:continue
  dx=x.astype(np.float32)-y[i].astype(np.float32);dist=dx[:,0]*dx[:,0]+dx[:,1]*dx[:,1]
  if d==3:dist=dist+dx[:,2]*dx[:,2]
  hit=[j for j in range(int(px[b]),int(px[b+1])) if dist[j]<=r*r and not(ign and i==j)][:k]
  exp[0,i*k:i*k+len(hit)]=i;exp[1,i*k:i*k+len(hit)]=hit
 ix=len(rows);case=O/f'case_{ix:04d}.txt';out=O/f'out_{ix:04d}.txt'
 case.write_bytes((f'{n} {m} {d} {k} {int(ign)} {dt} {r} {bx} {by}\n'+' '.join(map(str,px))+'\n'+' '.join(map(str,py))+'\n'+x.tobytes().hex()+'\n'+y.tobytes().hex()+'\n').encode())
 subprocess.run([str(exe),str(case),str(out),str(bn)],check=True,stdout=subprocess.DEVNULL)
 got=np.fromstring(out.read_text(),sep=' ',dtype=np.int64)[1:];ok=np.array_equal(got,exp.ravel())
 rows.append({'index':ix,'label':label,'bn':bn,'pass':bool(ok),'dt':dt,'d':d,'k':k,'bx':bx,'by':by,'r':r,'ignore':ign});assert ok,rows[-1]
rng=np.random.default_rng(2625)
for dt,d,k,bx,by,r,ign,bn in itertools.product(['f32','f16'],[2,3],[1,3,8,17,64],[1,3],[1,4],[0.,.75,2.],[False,True],[1,40]):
 n,m=13,9;typ=np.float16 if dt=='f16' else np.float32
 x=(rng.integers(-2,3,(n,d))/2).astype(typ);y=(rng.integers(-2,3,(m,d))/2).astype(typ);y[0]=x[0]
 px=np.linspace(0,n,bx+1,dtype=np.int64);py=np.linspace(0,m,by+1,dtype=np.int64)
 if bx==3:px[1]=px[2]
 verify('random',x,y,k,dt,px,py,r,ign,bn)
assert len(rows)==960

def target(label,n,m,d,k,dt,px,py,r=1.,ign=False,xx=None,yy=None):
 x=np.zeros((n,d),np.float32) if xx is None else np.asarray(xx,np.float32);y=np.zeros((m,d),np.float32) if yy is None else np.asarray(yy,np.float32)
 for bn in [1,40]:verify(label,x,y,k,dt,px,py,r,ign,bn)
target('D3',2,2,3,1,'f32',[0,1,2],[0,1,2]);target('fp32',2,2,2,1,'f32',[0,1,2],[0,1,2]);target('fp16',2,2,2,2,'f16',[0,1,2],[0,1,2])
target('empty',2,2,2,1,'f32',[0,0,2],[0,1,2]);target('missing',1,2,2,1,'f32',[0,1],[0,1,2]);target('r0',2,2,2,3,'f32',[0,1,2],[0,1,2],r=0.)
target('boundary',2,1,2,3,'f32',[0,2],[0,1],xx=[[1,0],[2,0]]);target('ign_global',4,3,2,3,'f32',[0,1,4],[0,2,3],ign=True)
for n in [9999,10000]:
 x=np.full((n,2),[8,0],np.float32);x[:2]=0;target('N'+str(n),n,1,2,1,'f32',[0,1,n],[0,0,1],xx=x)
assert len(rows)==980
summary={'result':'PASS','random_grid_runs':960,'target_cases':10,'target_runs':20,'total_runs':980,'bn':[1,40],'seed':2625,'oracle':'strict batch float32 original expression; input single-batch pointers [0,N] and [0,M]','cpu_only':True,'single_window_only_diff':True,'files':meta,'compile_command':command,'rows':rows}
(O/'results.json').write_bytes(json.dumps(summary,ensure_ascii=False,indent=2).encode())
notes='''# v2627-single-full — 单批合法全窗归约

基线：v2625-batch-contract；本包未提交平台，等待lead review。
唯一改动：RunRange窗口分支增加 `if (a.bx==1 && a.by==1) { xb=0; xe=a.n; xbe=xe; } else if (b<a.bx) { 原px窗 }`。
题面单batch ptr_x=[0,N]、ptr_y=[0,M]，该分支是合法同语义归约；诊断平台读取px端点路径差异。
不读、不外带ptr值；多批窗口、v2625标量逐j扫描、SetTiling、Process与其它全部代码不变。与v2626展开版组成2×2机制对照，未把展开引入本包。
host和两个头文件逐字节等于v2625；kernel替换前后逆变换逐字节一致，只有一个窗口hunk。

## 预登记
v2625基线c1=0.9585416666666666；v2626展开版实机也精确为0.9585416666666666（sid 6b155ef485ad43bbe0907a3e）。若v2627的c1恢复1.0，单批窗来源差异足以解释c1；若仍为0.95854档，则该窗归约不足以解释c1。
否则不归因。CPU测试不裁决平台机制。sid=未发；禁止本脚本提交。

## 验证
960随机网格 + 10专项分别bn=1/40共20次，总980次严格batch oracle逐元素PASS。
随机seed=2625，与v2625覆盖相同；只验证CPU核心，没有执行NPU/平台。
明细 `build/v2627_checks/results.json`；唯一diff `build/v2627_checks/kernel.diff`。

## 四文件MD5
'''
for f,v in meta.items():notes+=f"- `{f}`: {v['bytes']} B，MD5 `{v['md5']}`，same_as_v2625={v['same_as_v2625']}\n"
notes+='\n四文件总字节='+str(sum(v['bytes'] for v in meta.values()))+'；workspace=0沿用，CRLF=0、BOM=无。\n'
(dest/'NOTES.md').write_bytes(notes.encode())
created=[str((R/'build/v2627_make_check.py').relative_to(R))]+[str(p.relative_to(R)) for top in [dest,O] for p in sorted(top.rglob('*')) if p.is_file()]
(O/'new_files.json').write_bytes(json.dumps(created+['build/v2627_checks/new_files.json'],ensure_ascii=False,indent=2).encode())
print(json.dumps({k:v for k,v in summary.items() if k!='rows'},ensure_ascii=False,indent=2));print('READY FOR REVIEW; NO SUBMISSION; created',len(created)+1,'files')
