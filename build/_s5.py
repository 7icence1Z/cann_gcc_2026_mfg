import re
p='ops/radius/v2174-add-i32-cid/op_kernel/radius.cpp'
L=open(p,encoding='utf-8').read().splitlines()
bans={
 'Muls<int32_t>':r'Muls\s*<\s*int32_t',
 'Mul<int32_t>':r'\bMul\s*<\s*int32_t\s*>',
 'Adds<unsigned>':r'Adds\s*<\s*(uint|unsigned)',
 'And<int32_t>':r'\bAnd\s*<\s*int32',
 'Duplicate<int64_t>':r'Duplicate\s*<\s*int64',
 'Select(':r'\bSelect\s*\(',
 'CAST_FLOOR(code)':r'RoundMode::CAST_FLOOR',
 'PRINTF':r'\bPRINTF\b',
 'getenv':r'getenv',
 'float(unsigned)':r'\(float\)\s*\(\s*\(?\s*(?:unsigned|size_t|uint32_t|uint64_t|uint8_t|uint16_t)\b',
 'Cast(int32->float)':r'Cast\([^)]*\)\s*;?\s*//?.*int32.*float',
 'ArithProgression':r'ArithProgression',
 'CreateVecIndex':r'CreateVecIndex',
}
for name,pat in bans.items():
    hits=[(i,l.strip()) for i,l in enumerate(L,1) if re.search(pat,l)]
    code=[h for h in hits if not h[1].startswith('//')]
    print(f"{name:22s} all={len(hits):3d} code={len(code):3d}", [f"L{a}" for a,_ in code][:8])
# HALO_GP / G
for i,l in enumerate(L,1):
    if re.search(r'\bHALO_GP\b|constexpr int G\b|const int G\b|G\s*=\s*\d+',l) and ('define' in l or 'constexpr' in l or 'const ' in l):
        print('CONST',i,l.strip()[:120])
