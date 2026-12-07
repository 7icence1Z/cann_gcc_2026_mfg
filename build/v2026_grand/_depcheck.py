import re, os

pkg = 'v2025-us4-ultra'
base = open(f'ops/radius/{pkg}/op_kernel/radius.cpp', encoding='utf-8', newline='').read()
blk = open('build/v2026_grand/blk/csr_block.txt', encoding='utf-8', newline='').read()

KW = set('''if else for while return const constexpr static template class struct typename void bool int int8_t int16_t int32_t int64_t uint8_t uint16_t uint32_t uint64_t float half double char auto inline sizeof reinterpret_cast static_cast true false namespace using new delete this nullptr operator break continue enum public private union switch case default do goto typedef decltype __gm__ __aicore__ constexpr'''.split())

def idents(t):
    # strip comments and strings
    t = re.sub(r'//[^\n]*', ' ', t)
    t = re.sub(r'/\*.*?\*/', ' ', t, flags=re.S)
    t = re.sub(r'"[^"\n]*"', ' \'\'', t)
    return set(re.findall(r'\b[A-Za-z_]\w*\b', t))

bi = idents(blk)
# identifiers declared in block: assignments, declarations, struct members, template params
decl = set()
decl |= set(re.findall(r'\b(?:int32_t|int64_t|uint32_t|uint64_t|float|bool|int|half|auto|size_t|uint8_t)\s+([A-Za-z_]\w*)', blk))
decl |= set(re.findall(r'\bstruct\s+([A-Za-z_]\w*)', blk))
decl |= set(re.findall(r'\btemplate\s*<[^>]*>', blk) and re.findall(r'\b([A-Za-z_]\w*)\s*(?:,|>)', blk) or [])
decl |= set(re.findall(r'\bconst\s+[A-Za-z_]\w*\s+([A-Za-z_]\w*)', blk))
decl |= set(re.findall(r'LocalTensor<\w+>\s+([A-Za-z_]\w*)', blk))
decl |= set(re.findall(r'constexpr\s+int\s+(?:int\s+)?([A-Za-z_]\w*)', blk))
decl |= set(re.findall(r'for\s*\(\s*(?:int32_t|int64_t|uint32_t|int)\s+([A-Za-z_]\w*)', blk))
# struct member names of RadiusCsrUB / RadiusCsrNoSync -> treated as decl
decl |= {'RadiusCsrUB', 'RadiusCsrNoSync', 'RadiusGlobalCSR', 'RadiusCsrLoadPts', 'RadiusCsrCid'}

ext = sorted(x for x in bi - decl - KW)
missing = []
for x in ext:
    if x in base:
        continue
    missing.append(x)
print('external-ish idents:', len(ext))
print('NOT found anywhere in v2025 base:')
for x in missing:
    print('  ', x)
