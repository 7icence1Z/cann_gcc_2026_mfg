import sys,pathlib,shutil,hashlib,json
ROOT=pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'build'))
import devlab9502 as dl
BASE=pathlib.Path(__file__).resolve().parent
remote='/tmp/bench_c4c5_40aiv'
manifest={}
for pkg in ['v2571-yub','v2597-c3vec','v2599-c4cellub','v2606-c5fast']:
    src=ROOT/'ops/radius'/pkg; dst=BASE/pkg
    shutil.copytree(src,dst,dirs_exist_ok=True)
    hp=dst/'op_host/radius.cpp'
    txt=hp.read_bytes()
    anchor=b'int32_t num_cores_aiv = platform.GetCoreNumAiv();'
    assert txt.count(anchor)==1
    hp.write_bytes(txt.replace(anchor,anchor+b'\n        if (num_cores_aiv > 40) num_cores_aiv = 40;'))
    manifest[pkg]={}
    for rel in ['op_host/radius.cpp','op_kernel/radius.cpp','op_kernel/radius_tiling.h','op_kernel/tiling_key_radius.h']:
        p=dst/rel
        manifest[pkg][rel]={'source_md5':hashlib.md5((src/rel).read_bytes()).hexdigest(),'scratch_md5':hashlib.md5(p.read_bytes()).hexdigest()}
        dl.put_file(p,remote+'/src/'+pkg+'/'+rel)
    print('UPLOADED',pkg,flush=True)
(BASE/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8',newline='\n')
res=dl._req('/run','POST',{'cmd':'mkdir -p '+remote+'/logs '+remote+'/inst; cp /workspace/run_9502/radius.json '+remote+'/radius.json','timeout':30})
assert res['rc']==0,res
print('PREPARED',remote)
