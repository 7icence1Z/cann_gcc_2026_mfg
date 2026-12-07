from pathlib import Path
import hashlib, importlib.util, subprocess, json, itertools, sys, difflib
import numpy as np
sys.stdout.reconfigure(encoding='utf-8')
sys.dont_write_bytecode = True
R = Path(__file__).resolve().parents[1]
base = R / 'ops/radius/v2625-batch-contract'
dest = R / 'ops/radius/v2626-closed-unroll'
O = R / 'build/v2626_checks'
assert not dest.exists(), 'Refuse to overwrite an existing package'
assert not O.exists(), 'Refuse to overwrite an existing checks directory'
files = ['op_host/radius.cpp', 'op_kernel/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']
original = {f: (base/f).read_bytes() for f in files}
s = original['op_kernel/radius.cpp'].decode('utf-8')
old = '''    if (r > 0.0f) {
        for (int64_t j = xb; j < xe && cnt < k; ++j) {
            if (ignSame && j == i) { continue; }
            if (RadiusDist2<DD, FP16>(xbase, j, y0, y1, y2) <= r2) {
                RadiusPut(o0, o1, slot + cnt, i, j, a0, b0, a1, b1);
                ++cnt;
            }
        }
    }
'''
new = '''    if (r > 0.0f) {
        int64_t j = xb;
        for (; j + 4 <= xe; j += 4) {
            const float q0 = RadiusDist2<DD, FP16>(xbase, j + 0, y0, y1, y2);
            const float q1 = RadiusDist2<DD, FP16>(xbase, j + 1, y0, y1, y2);
            const float q2 = RadiusDist2<DD, FP16>(xbase, j + 2, y0, y1, y2);
            const float q3 = RadiusDist2<DD, FP16>(xbase, j + 3, y0, y1, y2);
            if (q0 <= r2) {
                if (!(ignSame && (j + 0) == i)) {
                    RadiusPut(o0, o1, slot + cnt, i, j + 0, a0, b0, a1, b1);
                    ++cnt;
                    if (cnt == k) { goto radius_done; }
                }
            }
            if (q1 <= r2) {
                if (!(ignSame && (j + 1) == i)) {
                    RadiusPut(o0, o1, slot + cnt, i, j + 1, a0, b0, a1, b1);
                    ++cnt;
                    if (cnt == k) { goto radius_done; }
                }
            }
            if (q2 <= r2) {
                if (!(ignSame && (j + 2) == i)) {
                    RadiusPut(o0, o1, slot + cnt, i, j + 2, a0, b0, a1, b1);
                    ++cnt;
                    if (cnt == k) { goto radius_done; }
                }
            }
            if (q3 <= r2) {
                if (!(ignSame && (j + 3) == i)) {
                    RadiusPut(o0, o1, slot + cnt, i, j + 3, a0, b0, a1, b1);
                    ++cnt;
                    if (cnt == k) { goto radius_done; }
                }
            }
        }
        for (; j < xe; ++j) {
            const float d2 = RadiusDist2<DD, FP16>(xbase, j, y0, y1, y2);
            if (d2 <= r2) {
                if (!(ignSame && j == i)) {
                    RadiusPut(o0, o1, slot + cnt, i, j, a0, b0, a1, b1);
                    ++cnt;
                    if (cnt == k) { break; }
                }
            }
        }
    }
radius_done:
'''
assert s.count(old) == 1
changed = s.replace(old, new, 1)
fnstart = s.index('__aicore__ inline void RadiusScanQuery(')
fnend = s.index('\n}\n', fnstart) + 3
newend = changed.index('\n}\n', fnstart) + 3
assert s[:fnstart] == changed[:fnstart]
assert s[fnend:] == changed[newend:]
assert 'for (int64_t pass' not in changed[fnstart:newend]
assert '(void)probe;' in changed[fnstart:newend] and '(void)bhead;' in changed[fnstart:newend]
O.mkdir(parents=True, exist_ok=False)
for f in files:
    p = dest/f; p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(changed.encode('utf-8') if f == 'op_kernel/radius.cpp' else original[f])
meta = {}
for f in files:
    data = (dest/f).read_bytes()
    assert b'\r\n' not in data and not data.startswith(b'\xef\xbb\xbf')
    meta[f] = {'bytes':len(data), 'md5':hashlib.md5(data).hexdigest(), 'same_as_v2625':data == original[f]}
assert sum(v['bytes'] for v in meta.values()) < 390000
assert all(meta[f]['same_as_v2625'] for f in files if f != 'op_kernel/radius.cpp')
diff = '\n'.join(difflib.unified_diff(s.splitlines(), changed.splitlines(), fromfile='v2625-batch-contract/op_kernel/radius.cpp', tofile='v2626-closed-unroll/op_kernel/radius.cpp', lineterm=''))+'\n'
(O/'kernel.diff').write_bytes(diff.encode('utf-8'))
sp = importlib.util.spec_from_file_location('hs', R/'tools/radius_hostsim.py')
hs = importlib.util.module_from_spec(sp); sp.loader.exec_module(hs)
core = hs.extract_core(str(dest/'op_kernel/radius.cpp'))
drv = hs.DRIVER[:hs.DRIVER.index('int main(')].replace('__SEG_ASSIGN__','').replace('__QBLK_ASSIGN__','').replace('__G_CAPR__','1000').replace('__G_SEG__','1').replace('__G_POLICY__','0')
a = drv.index('        // G_SEG=1'); b = drv.index('        a.x = xp;',a)
drv = drv[:a]+'''        a.bx=c.px.size()-1; a.by=c.py.size()-1; a.n=c.N; a.d=c.D;
        a.q0=c.M*bid/bn; a.q1=c.M*(bid+1)/bn;
        a.r=c.r; a.r2=c.r>0 ? c.r*c.r : 0; a.ignSame=c.ign;
        a.seg=true; a.closedWin=true; a.probe=false; a.bhead=false;
'''+drv[b:]
tu=O/'core.cpp';exe=O/'core.exe'
tu.write_bytes((hs.PRELUDE+hs.HELPER+hs.HALF_REF+core+drv+hs.IO_MAIN).encode('utf-8'))
command=[r'C:\mingw64\bin\g++.exe','-O2','-std=c++17','-w',str(tu),'-o',str(exe)]
subprocess.run(command,check=True)
rows=[]
def verify(label,x,y,k,dt,px,py,r,ign,bn):
    typ=np.float16 if dt=='f16' else np.float32
    x=np.asarray(x,dtype=typ);y=np.asarray(y,dtype=typ)
    n,d=x.shape;m=y.shape[0];bx=len(px)-1;by=len(py)-1
    exp=np.full((2,m*k),-1,dtype=np.int64)
    for i in range(m):
        b=int(np.searchsorted(py,i,side='right')-1)
        if r<=0 or b>=bx:continue
        dx=x.astype(np.float32)-y[i].astype(np.float32)
        dist=dx[:,0]*dx[:,0]+dx[:,1]*dx[:,1]
        if d==3:dist=dist+dx[:,2]*dx[:,2]
        hit=[j for j in range(int(px[b]),int(px[b+1])) if dist[j]<=r*r and not(ign and i==j)][:k]
        exp[0,i*k:i*k+len(hit)]=i;exp[1,i*k:i*k+len(hit)]=hit
    # Each execution uses fresh paths, never replacing a previous case/output.
    ix=len(rows);case=O/f'case_{ix:04d}.txt';out=O/f'out_{ix:04d}.txt'
    case.write_bytes((f'{n} {m} {d} {k} {int(ign)} {dt} {r} {bx} {by}\n'+' '.join(map(str,px))+'\n'+' '.join(map(str,py))+'\n'+x.tobytes().hex()+'\n'+y.tobytes().hex()+'\n').encode())
    subprocess.run([str(exe),str(case),str(out),str(bn)],check=True,stdout=subprocess.DEVNULL)
    got=np.fromstring(out.read_text(),sep=' ',dtype=np.int64)[1:]
    ok=np.array_equal(got,exp.ravel())
    rows.append({'index':ix,'label':label,'bn':bn,'pass':bool(ok),'dt':dt,'d':d,'k':k,'bx':bx,'by':by,'r':r,'ignore':ign})
    assert ok,rows[-1]
rng=np.random.default_rng(2625)
for dt,d,k,bx,by,r,ign,bn in itertools.product(['f32','f16'],[2,3],[1,3,8,17,64],[1,3],[1,4],[0.,.75,2.],[False,True],[1,40]):
    n,m=13,9;typ=np.float16 if dt=='f16' else np.float32
    x=(rng.integers(-2,3,(n,d))/2).astype(typ);y=(rng.integers(-2,3,(m,d))/2).astype(typ);y[0]=x[0]
    px=np.linspace(0,n,bx+1,dtype=np.int64);py=np.linspace(0,m,by+1,dtype=np.int64)
    if bx==3:px[1]=px[2]
    verify('random',x,y,k,dt,px,py,r,ign,bn)
assert len(rows)==960

def target(label,n,m,d,k,dt,px,py,r=1.,ign=False,xx=None,yy=None):
    x=np.zeros((n,d),np.float32) if xx is None else np.asarray(xx,np.float32)
    y=np.zeros((m,d),np.float32) if yy is None else np.asarray(yy,np.float32)
    for bn in [1,40]:verify(label,x,y,k,dt,px,py,r,ign,bn)
target('D3',2,2,3,1,'f32',[0,1,2],[0,1,2])
target('fp32',2,2,2,1,'f32',[0,1,2],[0,1,2])
target('fp16',2,2,2,2,'f16',[0,1,2],[0,1,2])
target('empty',2,2,2,1,'f32',[0,0,2],[0,1,2])
target('missing',1,2,2,1,'f32',[0,1],[0,1,2])
target('r0',2,2,2,3,'f32',[0,1,2],[0,1,2],r=0.)
target('boundary',2,1,2,3,'f32',[0,2],[0,1],xx=[[1,0],[2,0]])
target('ign_global',4,3,2,3,'f32',[0,1,4],[0,2,3],ign=True)
for n in [9999,10000]:
    x=np.full((n,2),[8,0],np.float32);x[:2]=0
    target('N'+str(n),n,1,2,1,'f32',[0,1,n],[0,0,1],xx=x)
assert len(rows)==980
summary={'result':'PASS','random_grid_runs':960,'target_cases':10,'target_runs':20,'total_runs':980,'bn':[1,40],'oracle':'strict [px[b],px[b+1]); missing/empty x batch -> (-1,-1); r<=0 empty; global ignore; float32 distance','seed':2625,'cpu_only':True,'outside_RadiusScanQuery_identical':True,'files':meta,'compile_command':command,'rows':rows}
(O/'results.json').write_bytes(json.dumps(summary,ensure_ascii=False,indent=2).encode('utf-8'))
notes='''# v2626-closed-unroll — 严格闭窗恢复四点展开

基线：v2625-batch-contract；父包 sid `6b15586385ad43bbe078449f`，公开c1 precision=0.9585416666666666。
本包状态：未提交平台。不得自动提交，等待用户review。

## 唯一变量
仅改变 `op_kernel/radius.cpp` 的 `RadiusScanQuery` 循环结构：
- 严格单段 `[xb,xe)` 不变；先计算 q0/q1/q2/q3，再按 j+0/1/2/3 依次比较、写入，满K `goto radius_done`。
- 剩余不足4点按标量尾段扫；无wrap；probe/bhead仍为无效参数。
- `r>0`、距离表达式、全局j==i剔除、尾槽(-1,-1)、RadiusPut守卫均不变。
- host、SetTiling、RunRange、Process与两个头文件逐字节保持v2625；完整kernel中函数外字节相同，生成器已断言。
- 明确diff：`build/v2626_checks/kernel.diff`。

## 预登记
- c1恢复precision_ratio=1.0：支持展开/代码生成机制解释v2625的c1退化。
- c1仍为0.95854档：展开不足以解释，下一步分离指针窗。
- 其它精度值逐值报告，不擅自归入上述两档；公开失败不写隐藏已修。
- 本包不提交平台；sid=未发。

## CPU验证
960随机网格运行（fp32/fp16×D2/D3×K1/3/8/17/64×Bx1/3×By1/4×r0/.75/2×ignore×bn1/40）PASS。
10专项×两bn=20运行PASS：D3、fp32、fp16、空批、缺批、r0、边界等号、global ignore、N9999、N10000。
总计980运行PASS。严格batch oracle，随机seed=2625。
只验证CPU核心；没有运行NPU或平台。明细：`build/v2626_checks/results.json`。

## 四文件
'''
for f,v in meta.items():notes+=f"- `{f}`: {v['bytes']} B，md5 `{v['md5']}`，same_as_v2625={v['same_as_v2625']}\n"
notes+='\nworkspace=0沿用；四文件总字节='+str(sum(v['bytes'] for v in meta.values()))+'；CRLF=0、BOM=无。\n'
(dest/'NOTES.md').write_bytes(notes.encode('utf-8'))
# List only outputs created by this operation (script itself is included).
created=[str((R/'build/v2626_make_check.py').relative_to(R))]+[str(p.relative_to(R)) for top in [dest,O] for p in sorted(top.rglob('*')) if p.is_file()]
(O/'new_files.json').write_bytes(json.dumps(created+['build/v2626_checks/new_files.json'],ensure_ascii=False,indent=2).encode())
print(json.dumps({k:v for k,v in summary.items() if k!='rows'},ensure_ascii=False,indent=2))
print('Created file count:',len(created)+1)
print('READY FOR REVIEW; NO PLATFORM SUBMISSION')
