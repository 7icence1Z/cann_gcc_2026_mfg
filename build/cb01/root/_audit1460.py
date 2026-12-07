# -*- coding: utf-8 -*-
"""Root-side static audit of v1460-gmask: AICore unsigned<->float ban + DataCopyPad ban."""
import io, re, hashlib

PKG = 'ops/radius/v1460-gmask/op_kernel/radius.cpp'
BASE = 'ops/radius/v940-c2vec/op_kernel/radius.cpp'

pk_txt = io.open(PKG, encoding='utf-8', newline='').read()
ba_txt = io.open(BASE, encoding='utf-8', newline='').read()
pk, ba = pk_txt.split('\n'), ba_txt.split('\n')
print('v1460 lines %d  v940 lines %d   CRLF %d  md5 %s' % (
      len(pk), len(ba), pk_txt.encode('utf-8').count(b'\r\n'),
      hashlib.md5(pk_txt.encode('utf-8')).hexdigest().upper()))

# ---------- A. AICore ban: (float)(<unsigned expression>) ----------
print('\n=== A. (float) / (double) casts — 逐条看实参是不是无符号 ===')
UNS = re.compile(r'(uint32_t|uint16_t|uint8_t|uint64_t|unsigned|size_t)\b')
casts = []
for i, s in enumerate(pk, 1):
    for m in re.finditer(r'\((float|double|half)\)\s*\(', s):
        casts.append((i, s.rstrip()))
print('total cast-as-expression sites: %d' % len(casts))
bad = []
for i, s in enumerate(pk, 1):
    for m in re.finditer(r'\((?:float|double|half)\)\s*\(([^()]*(?:\([^()]*\)[^()]*)*)\)', s):
        arg = m.group(1)
        # a bare unsigned cast inside the argument that is NOT wrapped by (int32_t)/(int64_t)
        if re.search(r'\((?:uint32_t|uint16_t|uint8_t|uint64_t|unsigned|size_t)\)', arg):
            if not re.search(r'\((?:int32_t|int64_t)\)', arg):
                bad.append((i, arg.strip(), s.rstrip()))
print('SUSPECT (unsigned cast directly inside a float cast, no int32_t bridge): %d' % len(bad))
for i, arg, s in bad:
    print('  L%d  arg=<%s>' % (i, arg))
    print('       %s' % s[:140])

# ---------- B. project-level DataCopyPad ban ----------
print('\n=== B. DataCopyPad: blockLen < 32 且 blockCount > 1 （A2 语义无效，项目级禁令）===')
dp = [(i, s) for i, s in enumerate(pk, 1) if 'blockLen' in s]
print('blockLen sites: %d' % len(dp))
for i, s in dp:
    print('  L%d %s' % (i, s.strip()[:130]))

print('\n--- 活路径 vs #if NRC_GM_PLANE 死码判定 ---')
for i, s in enumerate(pk, 1):
    if '#define NRC_GM_PLANE' in s or re.match(r'\s*#if\s+NRC_GM_PLANE', s) or re.match(r'\s*#if\s+!\s*NRC_GM_PLANE', s):
        print('  L%d %s' % (i, s.strip()[:100]))

# ---------- C. the new mask builder: integer-only? ----------
print('\n=== C. 掩码构造段：是否纯整数（无 float 中转）===')
anchors = [i for i, s in enumerate(pk, 1) if 'nwtot' in s or 'pmsk' in s]
if anchors:
    lo, hi = max(1, anchors[0] - 6), min(len(pk), anchors[-1] + 8)
    print('anchor span L%d..L%d' % (lo, hi))
    seg = pk[lo - 1:hi]
    for k, s in enumerate(seg, lo):
        if re.search(r'float|half|GetValue|SetValue|Adds|Muls|GatherMask', s):
            print('  L%d %s' % (k, s.rstrip()[:150]))
    fl = [k for k, s in enumerate(seg, lo) if re.search(r'\bfloat\b|\bhalf\b', s)]
    print('float/half lines inside mask span: %d  %s' % (len(fl), fl))

# ---------- D. Gather residue on the live path ----------
print('\n=== D. Gather / GatherMask 计数 ===')
print('  Gather(   : %d' % len(re.findall(r'\bGather\s*\(', pk_txt)))
print('  GatherMask( : %d' % len(re.findall(r'\bGatherMask\s*\(', pk_txt)))
print('  base Gather( : %d   base GatherMask( : %d'
      % (len(re.findall(r'\bGather\s*\(', ba_txt)), len(re.findall(r'\bGatherMask\s*\(', ba_txt))))
