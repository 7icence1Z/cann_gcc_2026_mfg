from pathlib import Path
import sys, importlib.util, subprocess, hashlib, difflib, json, itertools, collections, shutil
import numpy as np
sys.stdout.reconfigure(encoding='utf-8')
R=Path(__file__).resolve().parents[1]
BASE=R/'ops/radius/v2622-p0-dynd'; DEST=R/'ops/radius/v2628-empty-only'; O=R/'build/v2628_checks'
assert not DEST.exists() and not O.exists(), 'New-only task; do not overwrite any existing package or checks'
O.mkdir(); (DEST/'op_host').mkdir(parents=True); (DEST/'op_kernel').mkdir()
files=['op_host/radius.cpp','op_kernel/radius.cpp','op_kernel/radius_tiling.h','op_kernel/tiling_key_radius.h']
for f in files: shutil.copyfile(BASE/f,DEST/f)
p=DEST/'op_kernel/radius.cpp'; old=p.read_text(encoding='utf-8')
needle='        if (DD == 0) {'
assert old.count(needle)==1
insert='''        // [v2628] Empty existing x batch owns no neighbors; do not borrow other batches.
        if (a.seg && b < a.bx && a.px[b] == a.px[b + 1]) {
            for (int64_t c = 0; c < a.k; ++c) {
                RadiusPut(a.o0, a.o1, i * a.k + c, -1, -1, a0, b0, a1, b1);
            }
            continue;
        }
'''
new=old.replace(needle,insert+needle);p.write_bytes(new.encode('utf-8'))
assert new.replace(insert,'')==old
for f in files:
 if f!='op_kernel/radius.cpp': assert (BASE/f).read_bytes()==(DEST/f).read_bytes()
 assert b'\r\n' not in (DEST/f).read_bytes()
meta={f:{'bytes':len((DEST/f).read_bytes()),'md5':hashlib.md5((DEST/f).read_bytes()).hexdigest()} for f in files}
assert sum(x['bytes'] for x in meta.values())<390000
(O/'unique.diff').write_bytes(('\n'.join(difflib.unified_diff(old.splitlines(),new.splitlines(),fromfile='v2622/op_kernel/radius.cpp',tofile='v2628/op_kernel/radius.cpp',n=4))+'\n').encode('utf-8'))
spec=importlib.util.spec_from_file_location('hs',R/'tools/radius_hostsim.py');hs=importlib.util.module_from_spec(spec);spec.loader.exec_module(hs)
drv=hs.DRIVER[:hs.DRIVER.index('int main(')].replace('__SEG_ASSIGN__','').replace('__QBLK_ASSIGN__','').replace('__G_CAPR__','1000').replace('__G_SEG__','1').replace('__G_POLICY__','0')
a=drv.index('        // G_SEG=1');b=drv.index('        a.x = xp;',a)
drv=drv[:a]+'''        a.bx=(int64_t)c.px.size()-1; a.by=(int64_t)c.py.size()-1;
        a.n=c.N; a.d=c.D; a.q0=c.M*bid/bn; a.q1=c.M*(bid+1)/bn;
        if (a.q0 >= a.q1) continue;
        a.r=c.r; a.r2=(c.r>0.0f) ? c.r*c.r : 0.0f; a.ignSame=c.ign;
        a.seg=(a.bx>1 || a.by>1);
        const bool isSeg=(a.bx>1 || a.by>1);
        const bool small2d=(c.D==2 && c.K<64 && a.by<=a.bx && c.N<10000);
        const bool gate322=isSeg && small2d && c.fp16;
        a.closedWin=isSeg && !small2d;
        a.probe=isSeg && small2d && !c.fp16;
        a.bhead=gate322;
'''+drv[b:]
# Reset kernel-side flags after the old IOMODE helper: the replaced block removes it entirely.
exes={}
for tag,pkg in [('parent',BASE),('candidate',DEST)]:
 core=hs.extract_core(str(pkg/'op_kernel/radius.cpp'))
 core=core.replace('        if (DD == 0) {','''        if (a.seg && b < a.bx && a.px[b] == a.px[b+1]) { ++g_empty_eligible; }
        if (DD == 0) {''')
 if tag=='candidate':
  check='        if (a.seg && b < a.bx && a.px[b] == a.px[b + 1]) {'
  assert core.count(check)==1
  core=core.replace(check,check+'\n            ++g_empty_taken;')
 io=hs.IO_MAIN.replace('    return 0;\n}', '    printf("EMPTY %lld %lld\\n", g_empty_eligible + g_empty_taken, g_empty_taken);\n    return 0;\n}')
 # eligible probe placed immediately before DD0 is skipped by candidate continue; add taken back for total eligibility.
 tu=O/(tag+'.cpp');exe=O/(tag+'.exe');tu.write_bytes((hs.PRELUDE+hs.HELPER+hs.HALF_REF+'\nstatic long long g_empty_eligible=0, g_empty_taken=0;\n'+core+drv+io).encode('utf-8'))
 subprocess.run([r'C:\mingw64\bin\g++.exe','-O2','-std=c++17','-w',str(tu),'-o',str(exe)],check=True)
 exes[tag]=exe
patterns=[('single',[0,13],[0,9]),('nonempty',[0,4,8,13],[0,3,6,9]),('empty_mid',[0,4,4,13],[0,3,6,9]),('by_gt_bx',[0,0,13],[0,2,4,6,9])]
rng=np.random.default_rng(2628);rows=[];hist=collections.defaultdict(lambda:collections.Counter());case=O/'input.txt';out=O/'output.txt'
for dt,d,k,pattern,r,ign,bn,dense in itertools.product(['f32','f16'],[2,3],[1,3,8,17,64],patterns,[0.,.75,2.],[False,True],[1,40],[False,True]):
 name,px,py=pattern;n,m=13,9;typ=np.float16 if dt=='f16' else np.float32
 x=(np.zeros((n,d)) if dense else rng.integers(-2,3,(n,d))/2).astype(typ)
 y=(np.zeros((m,d)) if dense else rng.integers(-2,3,(m,d))/2).astype(typ);y[0]=x[0]
 case.write_bytes((f'{n} {m} {d} {k} {int(ign)} {dt} {r} {len(px)-1} {len(py)-1}\n'+' '.join(map(str,px))+'\n'+' '.join(map(str,py))+'\n'+x.tobytes().hex()+'\n'+y.tobytes().hex()+'\n').encode())
 target=[];isSeg=len(px)>2 or len(py)>2
 for i in range(m):
  b=int(np.searchsorted(py,i,side='right')-1)
  if isSeg and b<len(px)-1 and px[b]==px[b+1]:target.append(i)
 outputs={};counts={}
 for tag,exe in exes.items():
  proc=subprocess.run([str(exe),str(case),str(out),str(bn)],capture_output=True,text=True,encoding='utf-8',errors='replace',check=True)
  val=np.fromstring(out.read_text(),sep=' ',dtype=np.int64);assert len(val)==2*m*k+1
  outputs[tag]=val[1:].reshape(2,m*k)
  countline=[l for l in proc.stdout.splitlines() if l.startswith('EMPTY ')]
  assert len(countline)==1,(tag,proc.stdout)
  counts[tag]=list(map(int,countline[0].split()[1:]));assert counts[tag][0]==len(target),(tag,counts,target)
 assert counts['parent'][1]==0
 assert counts['candidate'][1]==len(target)
 expected=outputs['parent'].copy()
 changed_queries=0
 for i in target:
  changed_queries+=not np.all(outputs['parent'][:,i*k:(i+1)*k]==-1)
  expected[:,i*k:(i+1)*k]=-1
 assert np.array_equal(outputs['candidate'],expected),(dt,d,k,name,r,ign,bn,dense)
 group=f'{dt}/D{d}/K{k}/{name}/bn{bn}'
 hist[group].update(cases=1,eligible_queries=len(target),taken_queries=counts['candidate'][1],changed_queries=changed_queries)
 rows.append({'dtype':dt,'D':d,'K':k,'pattern':name,'r':r,'ignore':ign,'bn':bn,'dense':dense,'eligible':len(target),'taken':counts['candidate'][1],'changed':changed_queries})
summary={'cases':len(rows),'result':'PASS','oracle':'candidate equals parent on non-target queries; every existing segmented empty-x-batch query is (-1,-1); no full closed-window oracle imposed','parent_empty_eligible':sum(r['eligible'] for r in rows),'candidate_empty_taken':sum(r['taken'] for r in rows),'changed_target_queries':sum(r['changed'] for r in rows),'same_other_three_files':True,'diff_hunks':1,'source_meta':meta,'limits':'CPU core verification; SetTiling rules copied from v2622; actual device Process/cache ownership not simulated'}
(O/'results.json').write_bytes(json.dumps({'summary':summary,'histogram':hist,'rows':rows},ensure_ascii=False,indent=2).encode())
notes=f'''# v2628-empty-only — 只修已有空 x 批借点

父包：v2622-p0-dynd（已绑定sid 6b15495785ad43bbe041ff86，公开8/8、总WA）。
本包未提交；sid：未发。

## 唯一差异
在RadiusRunRange的DD==0分支前新增7行：a.seg && b<a.bx && a.px[b]==a.px[b+1]时，经RadiusPut把本查询两面K槽写-1，然后continue。
不改gate/probe/bhead、missing、host、浮点、输出Process。其余3上传文件逐字节同父包。唯一diff见build/v2628_checks/unique.diff。

## 预登记
- 公开保持8/8且顶层Pass：空批修复是充分修复。
- c2掉：公开参考与空批合同冲突；本发不作隐藏判负。
- 公开8/8且顶层WA：只排除该修复的充分性，不排除空批存在。

## CPU检查
{len(rows)}例PASS；bn1/40，fp16/fp32，D2/D3，K1/3/8/17/64，单批/非空多批/空批/By>Bx，r0/.75/2，ignore两档，随机与全重合点。
使用v2622真实SetTiling规则注入seg/closedWin/probe/bhead/d。精确oracle：空批目标查询两面全-1，非空与未触发输入逐位同父；不要求父包本就违反的全域闭窗规则通过。
累计机制条件满足查询={summary['parent_empty_eligible']}；候选新增分支实际执行={summary['candidate_empty_taken']}；父原非全-1而被修正的目标查询={summary['changed_target_queries']}。
计数插桩仅在临时CPU TU内，提交源码不含插桩。完整数据build/v2628_checks/results.json。仅一对input.txt/output.txt循环复用。
这是CPU core验证，不是目标设备性能/入口缓存行验证。

## 文件MD5
'''+''.join(f'- {f}: {v["md5"]}, {v["bytes"]} B\n' for f,v in meta.items())
(DEST/'NOTES.md').write_bytes(notes.encode('utf-8'))
print(json.dumps(summary,ensure_ascii=False,indent=2))
