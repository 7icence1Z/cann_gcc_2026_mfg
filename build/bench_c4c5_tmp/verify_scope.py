import pathlib,json,hashlib
B=pathlib.Path(__file__).resolve().parent;ROOT=B.parents[1]
man=json.loads((B/'manifest.json').read_text());bad=[]
for pkg,files in man.items():
 for rel,data in files.items():
  p=ROOT/'ops/radius'/pkg/rel
  if hashlib.md5(p.read_bytes()).hexdigest()!=data['source_md5']:bad.append(str(p))
print('Original frozen-package files checked:',sum(map(len,man.values())))
print('Changed originals:',bad)
assert not bad
text=(ROOT/'build/BENCH_C4_C5_910B.md').read_text(encoding='utf-8');assert not [c for c in text if ord(c)<32 and c not in '\n\t']
print('REPORT control characters: NONE')
