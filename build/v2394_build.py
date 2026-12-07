# -*- coding: utf-8 -*-
"""v2394-c4stage5：直方图照跑、只让阶段 5（cell 循环）空转 —— v2393-nohist 的配对包。

配对读法（不依赖任何单价）：
  T_hist    = T_2394 - T_2393      （直方图本身的价）
  T_stage56 = T_base - T_2394      （阶段 5+6 的价）
  T_rest    = T_2393 + T_2394 - T_base
闸谓词与 v2393-nohist 逐字相同：(DD == 2) && !FP16 && (a.n >= 16384) && (a.m > 1600)
"""
import io, hashlib, os, shutil

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2335-us4-fma')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2394-c4stage5')
FILES = [r'op_kernel\radius.cpp', r'op_host\radius.cpp',
         r'op_kernel\radius_tiling.h', r'op_kernel\tiling_key_radius.h']

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
p = os.path.join(DST, 'op_kernel', 'radius.cpp')
raw = io.open(p, 'rb').read()
assert b'\r' not in raw
L = raw.decode('utf-8').split('\n')

# --- 1) 闸声明：函数最外层，紧跟 `if (nq > ... pcap)` 之后 ---
hits = [i for i, s in enumerate(L) if 'nq > (int64_t)RadiusCsrUB<DD>::pcap' in s]
assert len(hits) == 1, hits
DECL = [
    u'    // [v2394-c4stage5 · 仪器] v2393-nohist 的**配对包**。',
    u'    //   v2393 把序言两条标量直方图跑空 ⇒ 每格 qn=0 ⇒ 阶段 5 的格循环整体 continue、阶段 6 也白写',
    u'    //   ⇒ 它的读数只能读成「直方图 + 阶段 5/6」的合计（实测 lane 28 919 700 → 7 816 084、poolg=0）。',
    u'    //   本包反过来：**直方图照跑，只让阶段 5 空转**。两发相减才得到直方图本身的价：',
    u'    //       T_hist = T_2394 - T_2393 ;  T_stage56 = T_base - T_2394。',
    u'    //   闸谓词与 v2393 逐字相同，且只用判题机直读量（DD/FP16 编译期，n 来自 v534 分箱）。',
    u'    const bool stage5Skip = (DD == 2) && !FP16 && (a.n >= 16384) && (a.m > 1600);'
]
L = L[:hits[0] + 1] + DECL + L[hits[0] + 1:]

# --- 2) 阶段 5 表头 continue ---
hits2 = [i for i, s in enumerate(L) if s.strip() == 'for (int32_t c = cB; c < cE; ++c) {']
assert len(hits2) == 1, hits2
i2 = hits2[0]
L = L[:i2 + 1] + [
    u'                if (stage5Skip) { continue; }   // [v2394] 阶段 5 空转（配对仪器）',
] + L[i2 + 1:]

b = '\n'.join(L).encode('utf-8')
io.open(p, 'wb').write(b)

ok = True
for rel in FILES:
    bb = io.open(os.path.join(DST, rel), 'rb').read()
    tt = bb.decode('utf-8')
    crlf, fffd = tt.count('\r\n'), tt.count('\ufffd')
    ctrl = sum(1 for c in tt if ord(c) < 32 and c not in '\n\t')
    if crlf or fffd or ctrl:
        ok = False
    print('  %-30s %8d B  md5 %s' % (rel, len(bb), hashlib.md5(bb).hexdigest()))
tot = sum(os.path.getsize(os.path.join(DST, r)) for r in FILES)
print('  kernel %+d B  合计 %d B  编码 %s' % (len(b) - len(raw), tot, 'PASS' if ok and tot < 399360 else 'FAIL'))
print('  闸声明 %d 处 / continue %d 处 / 阶段5 行号 %d'
      % (sum(1 for s in L if 'const bool stage5Skip' in s),
         sum(1 for s in L if 'if (stage5Skip) { continue; }' in s), i2 + 1))
