"""Run the repository gate and compare a controlled CPU driver in a private mirror."""
import importlib.util
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

import numpy as np


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
NAME = 'v715-phase3'
BASE = ROOT / 'ops/radius/v648-finegate'


def replace_once(src, old, new):
    assert src.count(old) == 1, old
    return src.replace(old, new)


def diagnostic(ab, suite, base):
    src = (suite / f'_tu_{NAME}_B.cpp').read_text(encoding='utf8')
    if base:
        src = replace_once(src, ab.SIM.extract_core(HERE / NAME / 'op_kernel/radius.cpp'),
                           ab.SIM.extract_core(BASE / 'op_kernel/radius.cpp'))
    else:
        anchor = '                GatherMask(c2.ReinterpretCast<int32_t>(), xyz, ix[8], true, 3 * nvu, {1, 1, 0, 0}, count);'
        src = replace_once(src, anchor, anchor + '''
                if (count != nvu) abort();
                ++plane_batches;
                for (uint32_t j=0; j<nvu; ++j) {
                    if (memcmp(c0.p+j, raw.p+3*j, 4) || memcmp(c1.p+j, raw.p+3*j+1, 4)
                        || memcmp(c2.p+j, raw.p+3*j+2, 4)) abort();
                }''')
    # Control output alignment and explicitly provide the parent's rounded DMA tail.
    src = 'static int skew, plane_batches;\n' + src
    src = replace_once(src, 'const int64_t PAD = 64;','const int64_t room = 80;')
    src = replace_once(src, '2 * PAD), 424242);','2 * room), 424242);\n'
                       '    const int64_t PAD = 64 + ((64 - (uintptr_t(big.data()) & 63)) & 63)/8 + skew;')
    src = replace_once(src, '    const int64_t col ', '    skew = argc > 8 ? atoi(argv[8]) : 0;\n'
                       '    c.xbuf.resize(c.xbuf.size()+32,0x55);\n    const int64_t col ')
    # Sentinel-check each row separately on a partial-owner call before the normal call.
    anchor = '        RadiusRunRange<DD, FP16>(a);'
    src = replace_once(src, anchor, '''        if (skew && a.k > 2) {
            const auto before = big;
            const int64_t l=a.q0*a.k, h=a.q1*a.k;
            RadiusRunRange<DD, FP16>(a, a.q0, a.q1, l+1, h, l, h-1);
            for (int64_t s=0; s<E; ++s) {
                if ((s<l+1 || s>=h) && before[PAD+s]!=o0[s]) abort();
                if ((s<l || s>=h-1) && before[PAD+E+s]!=o0[E+s]) abort();
            }
            std::copy(before.begin(),before.end(),big.begin());
        }
''' + anchor)
    src = replace_once(src, '    fprintf(stderr, "ST3 ', '    fprintf(stderr, "planes=%d\\n", plane_batches);\n    fprintf(stderr, "ST3 ')
    path = suite / ('parent.cpp' if base else 'candidate.cpp')
    path.write_text(src, encoding='utf8')
    exe = path.with_suffix('.exe')
    subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', str(path), '-o', str(exe)], check=True)
    return exe


def fixture(n, m, d, k, mode, dtype):
    rng = np.random.default_rng(715)
    x = rng.normal(size=(n,d)).astype(dtype)
    y = rng.normal(size=(m,d)).astype(dtype)
    r, ign = .35, False
    if mode == 'self':
        y = x.copy()
        r, ign = .8, True
    if mode == 'dense':
        x.fill(0)
        y.fill(0)
        r, ign = .25, True
    if mode == 'zero':
        r = 0.
    if mode == 'edge':
        x.fill(4)
        y.fill(0)
        ids = [j for j in (0, 31, 32, 63, 64, 127, 128, n-2, n-1) if j<n]
        for axis in range(d):
            group = ids[axis::d]
            x[group] = 0
            x[group,axis] = 1
        x[10] = [np.nextafter(dtype(1), dtype(2))] + [0]*(d-1)
        r, ign = 1., True
    return x.astype('f4'), y.astype('f4'), r, ign


def oracle(x, y, r, k, ign):
    out = np.full((2,len(y),k), -1, dtype='int64')
    if r > 0:
        for i, pt in enumerate(y):
            sq = (x - pt)**2
            dist = sq[:,0] + sq[:,1]
            if sq.shape[1] == 3:
                dist += sq[:,2]
            hits = np.flatnonzero(dist <= np.float32(r)*np.float32(r))
            if ign:
                hits = hits[hits != i]
            hits = hits[:k]
            out[0,i,:len(hits)] = i
            out[1,i,:len(hits)] = hits
    return out.tobytes()


def check_prefix(root, ab, suite):
    name = 'v716-prefix0'
    shutil.copytree(HERE / name, root / 'ops/radius' / name)
    subprocess.run([sys.executable,'-X','utf8','-B','build/_suite_vec.py',name], cwd=root, check=True)
    programs = []
    for tag, kernel in [('base',BASE), ('new',HERE / name)]:
        src = (suite / f'_tu_{name}_B.cpp').read_text(encoding='utf8')
        src = replace_once(src, ab.SIM.extract_core(HERE / name / 'op_kernel/radius.cpp'),
                           ab.SIM.extract_core(kernel / 'op_kernel/radius.cpp'))
        anchor = '__aicore__ inline float RadiusDist2(__gm__ uint8_t *base, int64_t j, float y0, float y1, float y2) {'
        src = 'static long long distance_calls;\n' + replace_once(src,anchor,anchor+'\n    ++distance_calls;')
        call = '        RadiusRunRange<DD, FP16>(a);'
        src = replace_once(src,call,'        distance_calls=0;\n'+call+
                           '\n        fprintf(stderr," pairs=%lld",distance_calls);')
        pp = suite / f'prefix-{tag}.cpp'
        pp.write_text(src,encoding='utf8')
        exe = pp.with_suffix('.exe')
        subprocess.run([ab.GXX,'-O2','-std=c++17','-w',str(pp),'-o',str(exe)],check=True)
        programs.append(exe)

    tests = [
        ('balanced', [0,224,448], [0,10,20], 'dense', 32, True, False),
        ('long-first', [0,384,448], [0,10,20], 'dense', 32, True, False),
        ('short-first', [0,64,448], [0,10,20], 'dense', 32, True, False),
        ('sparse', [0,384,448], [0,10,20], 'random', 32, True, False),
        ('edge', [0,64,448], [0,5,20], 'edge', 7, True, False),
        ('empty-x-batch', [0,0,448], [0,10,20], 'edge', 32, True, False),
        ('empty-y-batch', [0,224,448], [0,0,20], 'edge', 32, True, False),
        ('zeros', [0,384,448], [0,10,20], 'zero', 32, True, False),
        ('k1', [0,1,448], [0,3,20], 'dense', 1, True, False),
        ('no-probe', [0,224,448], [0,10,20], 'edge', 32, False, False),
        ('bhead', [0,224,448], [0,10,20], 'edge', 32, False, True),
        ('both-flags', [0,224,448], [0,10,20], 'edge', 32, True, True)]
    for typ in (np.float32, np.float16):
        for label,px,py,mode,k,probe,bhead in tests:
            n,m = px[-1],py[-1]
            x,y,r,ign = fixture(n,m,2,k,mode,typ)
            case = ab.REF._mk_case(x,y,r,k,px,py,ign,'f16' if typ==np.float16 else 'f32')
            ab.REF.dump_case(case, root/'case.txt')
            outputs, counts = [], []
            for exe in programs:
                out = root/'prefix.txt'
                run = subprocess.run([str(exe),str(root/'case.txt'),str(out),'1',str(m),'0',str(int(probe)),
                                      str(int(bhead))],capture_output=True,check=True)
                outputs.append(out.read_bytes())
                counts.append(list(map(int,re.findall(rb'pairs=(\d+)',run.stderr))))
            assert outputs[0] == outputs[1] and all(len(a)==m for a in counts), label
            expected = np.full((2,m,k),-1,dtype='int64')
            for i,pt in enumerate(y):
                lo,hi = px[0:2] if i < py[1] else px[1:3]
                sq = (x-pt)**2
                h = np.flatnonzero((sq[:,0]+sq[:,1] <= np.float32(r)*np.float32(r)) & (r>0))
                if ign:
                    h = h[h!=i]
                batch = h[(h>=lo) & (h<hi)]
                if probe and hi>lo:
                    result = np.concatenate((h[:len(batch)],h[h>=hi],h[h<lo]))
                elif bhead:
                    result = np.concatenate((batch,h))
                else:
                    result = np.concatenate((h[h>=lo],h[h<lo]))
                hits = result[:k]
                expected[0,i,:len(hits)] = i
                expected[1,i,:len(hits)] = hits
            parsed = np.fromstring(outputs[1],sep=' ',dtype='int64')[1:]
            assert parsed.tobytes()==expected.tobytes(), (label,'oracle')
            print(typ.__name__,label,'equal',f'pairs sum={sum(counts[0])}/{sum(counts[1])}',
                  f'peak={max(counts[0])}/{max(counts[1])}',flush=True)
    print(f'PASS {2*len(tests)} prefix fixtures')


def main():
    with tempfile.TemporaryDirectory(prefix='smallgrid715_') as tmp:
        root = Path(tmp)
        for rel in ('build/_suite_vec.py','build/research/2dtile/ab2dt.py','build/research/2dtile/shim2dt.h',
                    'build/research/2dtile/drv.cpp','tools/radius_ref.py','tools/radius_hostsim.py'):
            dest = root / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / rel, dest)
        shutil.copytree(HERE / NAME, root / 'ops/radius' / NAME)
        subprocess.run([sys.executable,'-X','utf8','-B','build/_suite_vec.py',NAME], cwd=root, check=True)
        loc = root / 'build/research/2dtile'
        spec = importlib.util.spec_from_file_location('ab',loc / 'ab2dt.py')
        ab = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ab)
        suite = loc / '_suite'
        parent, candidate = (diagnostic(ab,suite,b) for b in (True, False))
        # name, n, m, D, K, mode, blocks, output skew (int64 slots), batch mode
        tests = [
            ('typical',447,75,3,32,'random',20,0,0), ('dense',447,75,3,32,'dense',20,0,0),
            ('empty',447,75,3,32,'zero',20,0,0), ('partial',447,75,3,7,'edge',20,1,0),
            ('self',257,257,3,64,'self',40,0,0), ('one-query',447,1,3,32,'edge',1,0,0),
            ('min',256,8,3,1,'edge',1,0,0), ('max',512,8,3,64,'edge',1,0,0),
            ('gate-high',513,8,3,32,'random',1,0,0), ('gate-low',255,8,3,32,'random',1,0,0),
            ('nine-rows',447,9,3,32,'dense',1,0,0), ('wide-k',447,4,3,65,'random',1,0,0),
            ('d2',447,20,2,32,'random',20,0,0), ('multi-x',447,20,2,32,'random',20,0,1),
            ('multi-y',447,20,2,32,'random',20,0,2),
            ('seg-d3',447,20,3,32,'random',20,0,2)]
        tot = 0
        for typ in (np.float32, np.float16):
            for name,n,m,d,k,mode,bn,skew,batch in tests:
                x,y,r,ign = fixture(n,m,d,k,mode,typ)
                px = [0,n//2,n] if batch==1 else [0,n]
                py = [0,m//2,m] if batch else [0,m]
                case = ab.REF._mk_case(x,y,r,k,px,py,ign,'f16' if typ==np.float16 else 'f32')
                ab.REF.dump_case(case, root/'case.txt')
                outputs, stats = [], []
                for exe in (parent,candidate):
                    path = root/'out.txt'
                    run = subprocess.run([str(exe),str(root/'case.txt'),str(path),'1',str(bn),'0','0','0',str(skew)],
                                         capture_output=True,check=True)
                    outputs.append(path.read_bytes())
                    stats.append(dict((key,int(val)) for key,val in re.findall(r'(\w+)=(\d+)',run.stderr.decode())))
                assert outputs[0] == outputs[1], (typ,name,'parent')
                if not batch:
                    nums = np.fromstring(outputs[1],sep=' ',dtype='int64')[1:]
                    assert nums.tobytes() == oracle(x,y,r,k,ign), (typ,name,'oracle')
                active = 256<=n<=512 and d==3 and k<=64 and batch==0 and (m+bn-1)//bn<=8 and r>0
                assert (stats[1]['planes']>0)==active, (typ,name,stats)
                print(typ.__name__,name,'equal','plane batches',stats[1]['planes'],
                      *(f'{key}={stats[0][key]}/{stats[1][key]}' for key in ('set','get','gath','gmsk','vec','bar')),flush=True)
                tot += 1
        print(f'PASS {tot} differential fixtures')
        check_prefix(root, ab, suite)


if __name__ == '__main__':
    main()

