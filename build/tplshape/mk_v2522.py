# -*- coding: utf-8 -*-
"""v2522-entboot: replace the entry tiling fetch (48 B DataCopyPad + MTE2_S + 12 UB reads)
with 12 direct GM scalar reads.  Single variable.  No new API form.
Guard: asserts the exact old block is what we expect, and reports line deltas.
"""
import hashlib, io, sys

P = r'ops/radius/v2522-entboot/op_kernel/radius.cpp'
b = open(P, 'rb').read()
crlf = b.count(b'\r\n')
t = b.decode('utf-8')
L = t.split('\n')

assert L[5933].strip() == '{', repr(L[5933])
assert 'LocalTensor<uint32_t> tilUb' in L[5934], repr(L[5934])
assert 'tvQblk = tilUb.GetValue(11u);' in L[5963], repr(L[5963])
assert L[5964].strip() == '}', repr(L[5964])

new = '''    {
        //   ===== [v2522 · 唯一变量] 入口 tiling 取数：48 B `DataCopyPad` + `MTE2_S` 往返 => 12 次 GM 标量读 =====
        //   改前（父包 v2517）：LocalTensor + DataCopyPad(48 B) + SetFlag/WaitFlag<MTE2_S> + 12 x tilUb.GetValue
        //       = **一整个 GM->UB 往返**（entrytax_REPORT.md L145 实测 +0.32 us，100% 落在 aiv_mte2_time）
        //       + 12 次 UB 标量读（7.4 cycle/次，radius.cpp L1560 的 v867 注释口径）。
        //   改后（本包）：12 次 **GM 标量读**（73 cycle/次，OPLAW §2 由 v886 的 68/78 与 celltab 的 73.4 定值）
        //       = 12 x 73 = 876 cycle = 0.487 us，**不发 DMA、不等 MTE2_S**。
        //   目的：入口的 GM 往返从 2 次（tiling + x）降到 1 次（只剩 x）。
        //   => 省下的是 0.32（实测入口税）到 0.69（整次往返上限）之间的一段，账见 NOTES.md 预登记表。
        //   ⚠️ 取数形态零新增：`reinterpret_cast<__gm__ uint32_t *>(p)` + 标量下标读，
        //      与本文件 L160/L170（RadiusDist2）、L307/L312（RadiusLoadPoint）逐字同形。
        //   ⚠️ 槽位来源：本函数 L5909-L5920 的 12 条 static_assert(__builtin_offsetof(...)) 已把
        //      n=0/m=4/d=8/k=12/bx=16/by=20/isFp16=24/ignoreSame=28/r2=32/r=36/spin=40/qblk=44 钉死
        //      => `tg[i]` 与 `tilUb.GetValue(i)` 读的是同一个 48 B 块的同一个 4 B 槽，逐字节同源。
        //   ⚠️ 不越界：只读 [tiling, tiling+48)，与父包 DataCopyPad 的 blockLen(=sizeof) 完全相同。
        const __gm__ uint32_t *tg = reinterpret_cast<__gm__ uint32_t *>(tiling);
        tvN    = tg[0];
        tvM    = tg[1];
        tvD    = tg[2];
        tvK    = tg[3];
        tvBx   = tg[4];
        tvBy   = tg[5];
        tvFp16 = tg[6];
        tvIgn  = tg[7];
        union { uint32_t u; float f; } cvR2;
        cvR2.u = tg[8];
        tvR2   = cvR2.f;
        union { uint32_t u; float f; } cvR;
        cvR.u  = tg[9];
        tvR    = cvR.f;
        tvSpin = tg[10];
        tvQblk = tg[11];
    }'''.split('\n')

before = len(L)
L = L[:5933] + new + L[5964:]
out = '\n'.join(L)
open(P, 'w', newline='\n', encoding='utf-8').write(out)
b2 = open(P, 'rb').read()
print('lines %d -> %d  (delta %+d)' % (before, len(L), len(L) - before))
print('bytes %d -> %d  (delta %+d)' % (len(b), len(b2), len(b2) - len(b)))
print('CRLF before=%d after=%d' % (crlf, b2.count(b'\r\n')))
print('md5 %s' % hashlib.md5(b2).hexdigest())
print('DataCopyPad left in file: %d ; tilUb left: %d' %
      (b2.count(b'DataCopyPad'), b2.count(b'tilUb')))
