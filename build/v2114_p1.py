
# -*- coding: utf-8 -*-
import os, shutil, hashlib
ROOT = r'D:\cann_gcc_2026_mfg'
SRC = os.path.join(ROOT,'ops','radius','v2102-c3-csr-unlock')
DST = os.path.join(ROOT,'ops','radius','v2114-c6-csr-true')
NL = chr(10); BS = chr(92)
if os.path.exists(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
kf = os.path.join(DST,'op_kernel','radius.cpp'); hf = os.path.join(DST,'op_host','radius.cpp')
raw = open(kf,'rb').read()
assert b'\r\n' not in raw and b'\r\n' not in open(hf,'rb').read(), 'CRLF'
src = raw.decode('utf-8')
print('parent bytes=%d md5=%s' % (len(raw), hashlib.md5(raw).hexdigest()))
ANCHOR = 'template <int DD, bool FP16, class SyncFn>' + NL + '__aicore__ inline bool RadiusGlobalCSR('
assert src.count(ANCHOR) == 1
HELP = NL.join([
 '// ===== [v2114] 逐命中标量写回（k % 4 != 0 且垫存区装不下时的唯一通道）=====',
 '//   a.o1 / a.o0 是 11 B 槽的 int64 输出；标量 GM 存**不受** 32 B 写粒度约束（AGENTS §4 第 1 条',
 '//   管的是向量 / DMA 写），代价是每槽一次 GM 标量存（约 20~39 cycle/查询）。',
 '#define RADIUS_ROWSCAL(_dst, _base, _src, _off, _n) ' + BS,
 '    do { ' + BS,
 '        for (int32_t _t = 0; _t < (int32_t)(_n); ++_t) { ' + BS,
 '            (_dst)[(int64_t)(_base) + (int64_t)_t] = ' + BS,
 '                (int64_t)(int32_t)(_src).GetValue((uint32_t)((_off) + (int64_t)_t)); ' + BS,
 '        } ' + BS,
 '    } while (0)',
 '',
 '#ifdef RADIUS_PROBE',
 '// ===== [v2114] 32 B 写粒度自检（探针 id 20 = 受检次数 / 21 = 违例次数）=====',
 '//   真机规则：向量 / DMA **写**的基址必须落在 32 B 边界，否则 507035。',
 '//   这里只判**相对偏移**；GM 基址对齐由 host 门（o0/o1 & 63）＋本函数布局（每个平面 +31 & ~31）保证。',
 '__aicore__ inline void RadiusAlnProbe(int64_t byteOff, int64_t byteLen) {',
 '    RadiusProbeHook(20, 1);',
 '    if (((byteOff & 31) != 0) || ((byteLen & 7) != 0)) { RadiusProbeHook(21, 1); }',
 '}',
 '#define RPAD(off, len) RadiusAlnProbe((int64_t)(off), (int64_t)(len))',
 '#else',
 '#define RPAD(off, len) do {} while (0)',
 '#endif',
 '', ''])
src = src.replace(ANCHOR, HELP + ANCHOR, 1)
open(kf,'wb').write(src.encode('utf-8'))
print('P1 ok bytes=%d' % len(src.encode('utf-8')))
