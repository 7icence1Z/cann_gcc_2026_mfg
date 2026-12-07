import io, os, re, shutil, hashlib

ROOT = r'D:\cann_gcc_2026_mfg'
SRC = os.path.join(ROOT, 'ops', 'radius', 'v711-c6space')
DST = os.path.join(ROOT, 'ops', 'radius', 'v717-spfix')
if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
print('copied ->', DST)

p = os.path.join(DST, 'op_kernel', 'radius.cpp')
text = io.open(p, encoding='utf-8', newline='').read()
assert '\r\n' not in text
lines = text.split('\n')
print('src lines', len(lines))

# ---- 1. 常量四行 ----
old_c = ['constexpr int64_t SP_NSMAX = 8;      // 每轴 cell 数上限 ⇒ NC = NS0*NS1 <= 64（建表成本 ∝ NC）',
         'constexpr int64_t SP_CEMAX = 1024;   // 单 cell 点数上限（= 查询期按 cell 取道的宽度）',
         'constexpr int64_t SP_SCAN  = 2048;   // 位图回序时一次 `GatherMask` 覆盖多少位',
         'constexpr int64_t SP_CH    = 1024;   // 建表分块点数（UB 里一次处理多少个点）']
new_c = ['constexpr int64_t SP_NSMAX = 8;     // 每轴 cell 数上限 ⇒ NC = NS0*NS1 <= 64（建表成本 ∝ NC）',
         'constexpr int64_t SP_CEMAX = 512;   // 单 cell 点数上限（= 查询期按 cell 取道的宽度）',
         'constexpr int64_t SP_SCAN  = 1024;  // 位图回序时一次 `GatherMask` 覆盖多少位',
         'constexpr int64_t SP_CH    = 512;   // 建表分块点数（UB 里一次处理多少个点）']
hit = 0
for i, ln in enumerate(lines):
    if ln in old_c:
        lines[i] = new_c[old_c.index(ln)]
        hit += 1
assert hit == 4, hit

# ---- 2. UB 账单注释三行 ----
i = [k for k, ln in enumerate(lines) if ln.startswith('// UB（256 B 对齐，单位 B）')]
assert len(i) == 1, i
i = i[0]
assert lines[i + 1].startswith('//   oTAB 98304/32768'), lines[i + 1]
assert lines[i + 2].startswith('//   oCNT/oST/oCU'), lines[i + 2]
lines[i] = ('// UB（256 B 对齐，单位 B）：oX0 0/33024、oX1 33024/33024（各 8256 f = n + 64 补位）、'
            'oSID 66048/34816（8704 i32 = n + 8*nc 填充，')
lines[i + 1] = ('//   点字节偏移 `origId*4`，cell 主序）、oTAB 100864/32768（常量表 `e*4`）、oRW 133632/4096、'
                'oIX 137728/2048、oBM 139776/1280、oMK 141056/512、')
lines[i + 2] = ('//   oCNT/oST/oCU 各 256、oSC 142336/10240 ⇒ **ubEnd = 152576 B（79.2% of 192 KB、'
                '149.0 KB；距 188 KB 闸 34 KB）**。')

# ---- 3. 换实现 ----
body = io.open(os.path.join(ROOT, 'build', '_v717_body.cpp'), encoding='utf-8', newline='').read()
assert '\r\n' not in body
SIG = '__aicore__ inline bool RadiusSpatialScan(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,'
sig = [k for k, ln in enumerate(lines) if ln.strip() == SIG]
assert len(sig) == 1, sig
s = sig[0] - 1                       # 带上 template <int DD> 那行
assert lines[s].strip() == 'template <int DD>', lines[s]
tail = [k for k, ln in enumerate(lines) if ln.strip() == '#endif  // RADIUS_HAVE_VEC']
assert tail and min(tail) > s, tail
e = min(tail)
j = e - 1
while j > s and lines[j].strip() == '':
    j -= 1
assert lines[j].strip() == '}', repr(lines[j])
e = j + 1
out = lines[:s] + body.rstrip('\n').split('\n') + [''] + lines[e:]
new = '\n'.join(out)
assert '\r\n' not in new
io.open(p, 'w', encoding='utf-8', newline='\n').write(new)

raw = io.open(p, 'rb').read()
print('new bytes', len(raw), 'crlf', raw.count(b'\r\n'), 'md5', hashlib.md5(raw).hexdigest().upper())
print('lines', new.count('\n') + 1)
for pat in ['SP_CEMAX = 512', 'SP_SCAN  = 1024', 'SP_CH    = 512', 'ubEnd = 152576',
            'WholeReduceMax(fC, fB', 'Duplicate(fB[cul]', 'acc += ((cv + 7) & (~7))']:
    print(('OK  ' if pat in new else 'MISS'), pat, new.count(pat))
