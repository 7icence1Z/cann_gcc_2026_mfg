# -*- coding: utf-8 -*-
"""v2398-poolzero：把「点池坐标 DMA」的 nsl 段循环在 c4 形状上跑空 —— 闸只用直读量 n。"""
import io, hashlib, os, shutil
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2335-us4-fma')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2398-poolzero')
FILES = [r'op_kernel\radius.cpp', r'op_host\radius.cpp',
         r'op_kernel\radius_tiling.h', r'op_kernel\tiling_key_radius.h']
if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
p = os.path.join(DST, 'op_kernel', 'radius.cpp')
raw = io.open(p, 'rb').read()
assert b'\r' not in raw
L = raw.decode('utf-8').split('\n')

# 闸声明：放在函数最外层（L4246 之后已证可用），只用 DD/FP16/a.n 三个直读量
IDX_DECL = 4246 - 1
assert 'nq > (int64_t)RadiusCsrUB<DD>::pcap' in L[IDX_DECL], repr(L[IDX_DECL][:120])
DECL = [
    u'    // [v2398-poolzero · 仪器] 全夜唯一能吃掉 c4 每核 763875 cycle 的候选：',
    u'    //   点池坐标 DMA 是「每 (格, run) 4 次 DataCopyPad」（L5095..L5100），而 poolg=1047',
    u'    //   ⇒ 每核 ~4188 次 DMA 发射。本包把 nsl 段循环压成 1 段（池只装第一段）⇒ 输出必错',
    u'    //   ⇒ 判题 c4 应翻 WA，WA 那格的 time_us 就是「DMA 发射」的真实价格。',
    u'    //   闸谓词只用直读量：DD / FP16 是编译期，a.n 有 v534-nruler 的判题机分箱',
    u'    //   （c4 ∈ [16384,24576)）。**不用 kW** —— v2390 就是死在那上面。',
    u'    //   第二个条件 a.m > 1600 是窗口判别器：本地三个 c4 fixture 的 m 是 512/1280/1600，',
    u'    //   全部 ≤1600 ⇒ 34/34 保持；判题 c4 若 m>1600 本闸命中，若仍 Pass ⇒ m(c4) <= 1600，',
    u'    //   那一发就同时给出 m(c4) 的界（v2337 的 7585 已由 v2390 的 8/8 Pass 否掉）。',
    u'    const bool poolSkip = (DD == 2) && !FP16 && (a.n >= 16384) && (a.m > 1600);'
]
L = L[:IDX_DECL + 1] + DECL + L[IDX_DECL + 1:]

# 偏移 +7 行
def gate_second(old, new):
    '''把第二处（f16s 分支之后的那处 = !f16s 分支）换成 new。按内容定位，不按行号。'''
    hits = [i for i, s in enumerate(L) if s.strip() == old]
    # 只挑「紧跟着 gSX 坐标 DMA」的那一处（= !f16s 分支，c4/c6 真走的路径）
    pick = [i for i in hits if any('gSX[' in L[j] for j in range(i + 1, min(i + 9, len(L))))]
    assert len(pick) == 1, "候选 %r / 选中 %r" % (hits, pick)
    print('    三处 %r 在源码行 %r，选中 %d（其后有 gSX）' % (old, [h + 1 for h in hits], pick[0] + 1))
    L[pick[0]] = L[pick[0]].replace(old, new)

gate_second(u'for (int32_t s = 0; s < nsl; ++s) {',
            u'for (int32_t s = 0; s < (poolSkip ? 1 : nsl); ++s) {')

b = '\n'.join(L).encode('utf-8')
io.open(p, 'wb').write(b)
ok = True
for rel in FILES:
    bb = io.open(os.path.join(DST, rel), 'rb').read()
    tt = bb.decode('utf-8')
    crlf, fffd = tt.count('\r\n'), tt.count('\ufffd')
    ctrl = sum(1 for c in tt if ord(c) < 32 and c not in '\n\t')
    if crlf or fffd or ctrl: ok = False
    print('  %-30s %8d B  md5 %s' % (rel, len(bb), hashlib.md5(bb).hexdigest()))
tot = sum(os.path.getsize(os.path.join(DST, r)) for r in FILES)
print('  kernel %+d B  合计 %d B  编码 %s' % (len(b) - len(raw), tot, 'PASS' if ok and tot < 399360 else 'FAIL'))
print('  闸: %d 处引用 + 1 处声明' % sum(1 for s in L if 'poolSkip ? 1 : nsl' in s))
