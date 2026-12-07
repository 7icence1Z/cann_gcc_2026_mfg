from pathlib import Path
import hashlib,re,difflib
root=Path(__file__).resolve().parents[1]
src=root/'ops/radius/v324-nospin'; dst=root/'ops/radius/v2614-hidden-clean'
assert dst.exists() and not (dst/'NOTES.md').exists(), 'only resume our incomplete copy'
rels=['op_host/radius.cpp','op_kernel/radius.cpp','op_kernel/radius_tiling.h','op_kernel/tiling_key_radius.h']
for rel in rels:
 p=dst/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes((src/rel).read_bytes().replace(b'\r\n',b'\n'))
p=dst/'op_kernel/radius.cpp'; s=p.read_text(encoding='utf-8'); ref=(root/'ops/radius/v2613-hidden-bundle/op_kernel/radius.cpp').read_text(encoding='utf-8')
def change(old,new):
 global s
 assert s.count(old)==1,(old[:80],s.count(old))
 s=s.replace(old,new)
change('    int64_t n;        // x 的点数','    int64_t n;        // x 的点数\n    int64_t d = 2;    // dynamic DD == 0 dimension')
a=s.index('template <int DD, bool FP16>\n__aicore__ inline float RadiusDist2');b=s.index('// [v273] 按本核',a)
ra=ref.index('template <int DD, bool FP16>\n__aicore__ inline float RadiusDist2');rb=ref.index('// [v273] 按本核',ra)
s=s[:a]+ref[ra:rb]+s[b:]
a=s.index('template <int DD, bool FP16>\n__aicore__ inline void RadiusScanQuery');b=s.index('// 一个核负责的查询区间',a)
ra=ref.index('template <int DD, bool FP16>\n__aicore__ inline void RadiusScanQuery');rb=ref.index('// 一个核负责的查询区间',ra)
s=s[:a]+ref[ra:rb]+s[b:]
change('        if (FP16) {\n            __gm__ uint16_t *yh','        if (DD != 0 && FP16) {\n            __gm__ uint16_t *yh')
change('        } else {\n            __gm__ float *yf','        } else if (DD != 0) {\n            __gm__ float *yf')
change('a0, b0, a1, b1, a.probe, xbe, a.n, a.bhead);','a0, b0, a1, b1, a.probe, xbe, a.n, a.bhead, a.y, a.d);')
change('        args_.n = static_cast<int64_t>(td.n);','        args_.n = static_cast<int64_t>(td.n);\n        args_.d = static_cast<int64_t>(td.d);')
old=re.search(r'        const bool gate322 = .*?;',s,re.S).group()
change(old,'        const bool gate322 = (td.bx > 1u || td.by > 1u) && (td.isFp16 != 0u);')
old='''                b = a.bx - 1;          // host 已保证 bx >= 1
                xb = a.px[b];
                xbe = a.px[b + 1];
                xe = a.n;              // [v307] 第一段 = 后缀 [px[b], n)'''
new='''                if (a.bx > 0) {
                    b = a.bx - 1;
                    xb = a.px[b];
                    xbe = a.px[b + 1];
                    xe = a.n;
                }'''
change(old,new)
a=s.index('    const bool fp16 = (td_.isFp16 != 0u);',s.index('KernelRadius<DT_X>::Process'));b=s.index('\n}\n\ntemplate <typename DT_X>',a)
ra=ref.index('    const bool fp16 = (td_.isFp16 != 0u);',ref.index('KernelRadius<DT_X>::Process'));rb=ref.index('\n}\n\ntemplate <typename DT_X>',ra)
s=s[:a]+ref[ra:rb]+s[b:]
assert 'if (xbe <= xb)' not in s and 'if (a.seg && xbe <= xb)' not in s
p.write_bytes(s.encode())
p=dst/'op_host/radius.cpp';h=p.read_text(encoding='utf-8');old='        context->SetBlockDim(block_dim);';assert h.count(old)==1
h=h.replace(old,'        if ((k & 7) != 0) { block_dim = 1; }\n'+old);p.write_bytes(h.encode())
notes='''# v2614-hidden-clean

Baseline: v324-nospin. One combined hidden-axis shot explicitly requested by user.

1. Kernel SetTiling: gate322 is segmented fp16 only; original probe/bhead retained.
2. Exact v2613 DD==0 dynamic-D distance/query plumbing and dispatch, args.d=td.d; D=2/3 retain specialized arithmetic.
3. Host: K%8!=0 forces block_dim=1. Public K in {8,32,64}: no-op.

Original empty-batch behavior retained: no xbe<=xb short-circuit. b>=bx still clamps to last x batch, guarded by a.bx>0. No other batch/window changes.

Expected [UNVERIFIED]: public c1..c8 precision=1, hidden robustness improved. Falsifier: any public non-Pass or precision<1. Combined fixes cover three disjoint hidden axes in one expressly authorized shot; not a performance experiment.

Submission: not yet submitted.

Checks: four source files <55 KB total; LF-only, no BOM; workspace[0]=0; no unsigned/floating numeric casts added.
Baseline MD5 / final bytes:
'''
total=0
for rel in rels:
 b=(dst/rel).read_bytes();assert b'\r' not in b and not b.startswith(b'\xef\xbb\xbf');total+=len(b)
 notes+=f'- {rel}: {hashlib.md5((src/rel).read_bytes()).hexdigest()}; {len(b)} bytes\n'
assert total<55000
assert 'currentWorkspace[0] = 0;' in h
(dst/'NOTES.md').write_bytes(notes.encode())
print('TOTAL',total,'CRLF=0 BOM=False workspace[0]=0')
for rel in ['op_host/radius.cpp','op_kernel/radius.cpp']:
 print(''.join(difflib.unified_diff((src/rel).read_text(encoding='utf-8').splitlines(True),(dst/rel).read_text(encoding='utf-8').splitlines(True),fromfile='v324/'+rel,tofile='v2614/'+rel)))
