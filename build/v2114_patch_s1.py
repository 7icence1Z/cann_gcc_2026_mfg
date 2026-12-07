
# -*- coding: utf-8 -*-
import os, shutil, hashlib
ROOT = r'D:\cann_gcc_2026_mfg'
SRC = os.path.join(ROOT,'ops','radius','v2102-c3-csr-unlock')
DST = os.path.join(ROOT,'ops','radius','v2114-c6-csr-true')
NL = chr(10)
if os.path.exists(DST):
    raise SystemExit('DST exists: %s' % DST)
shutil.copytree(SRC, DST)
kf = os.path.join(DST,'op_kernel','radius.cpp'); hf = os.path.join(DST,'op_host','radius.cpp')
raw = open(kf,'rb').read()
if b'\r\n' in raw or b'\r\n' in open(hf,'rb').read():
    raise SystemExit('CRLF found')
src = raw.decode('utf-8')
L = src.split(NL)
print('kernel lines=%d bytes=%d md5=%s' % (len(L), len(raw), hashlib.md5(raw).hexdigest()))

def at(n):
    return L[n-1]

def splice(a, b, new, chk_first=None, chk_last=None):
    if chk_first is not None and chk_first not in at(a):
        raise SystemExit('first-line assert %d: %r' % (a, at(a)))
    if chk_last is not None and chk_last not in at(b):
        raise SystemExit('last-line assert %d: %r' % (b, at(b)))
    L[a-1:b] = new.split(NL)

def ins_before(a, new, chk=None):
    if chk is not None and chk not in at(a):
        raise SystemExit('insert assert %d: %r' % (a, at(a)))
    L[a-1:a-1] = new.split(NL)

PROBE = r'''#ifdef RADIUS_PROBE
// ===== [v2114] 32 B 写粒度自检（探针 id 20 = 受检次数 / 21 = 违例次数）=====
//   真机规则（AGENTS §4 第 1 条）：向量 / DMA **写** 的基址必须落在 32 B 边界，否则 507035。
//   这里只判**相对偏移**；GM 基址本身的对齐由 host 门（`o0/o1 & 63`）与本函数的布局
//   （每个平面 `+31 & ~31`）保证。长度不是 8 B 整数倍也记违例（本包每个写回都该是）。
__aicore__ inline void RadiusAlnProbe(int64_t byteOff, int64_t byteLen) {
    RadiusProbeHook(20, 1);
    if (((byteOff & 31) != 0) || ((byteLen & 7) != 0)) { RadiusProbeHook(21, 1); }
}
#define RPAD(off, len) RadiusAlnProbe((int64_t)(off), (int64_t)(len))
#else
#define RPAD(off, len) do {} while (0)
#endif

template <int DD, bool FP16, class SyncFn>'''.replace('`', chr(96))
ins_before(3732, PROBE, 'template <int DD, bool FP16, class SyncFn>')
dup = 0
for i in range(3730, 3762):
    if L[i].startswith('template <int DD, bool FP16, class SyncFn>') and L[i-1].startswith('#endif'):
        del L[i]; dup += 1; break
if dup != 1:
    raise SystemExit('template dedup failed')
open(os.path.join(DST,'_s1.txt'),'w',newline=chr(10)).write(NL.join(L))
print('STAGE1 OK  lines=%d' % len(L))
