
# -*- coding: utf-8 -*-
import os
ROOT = r'D:\cann_gcc_2026_mfg'
hf = os.path.join(ROOT,'ops','radius','v2114-c6-csr-true','op_host','radius.cpp')
NL = chr(10)
src = open(hf,'rb').read().decode('utf-8')
OLD = NL.join([
'        const bool kW_h = ((k & 7) != 0);',
'        const bool f16d2 = (dtype_x == ge::DT_FLOAT16) && (d == 2);',
'        const bool csr_shaped = (SMALL_US == 0u) && (bx <= 1u) && (by <= 1u) &&',
'                                ((d == 2) || (d == 3)) && (num_cores_aiv == 40) &&',
'                                (n >= 4096) && (n <= 16777216) &&',
'                                (m >= (kW_h ? 1024 : 512)) && (m <= 131072) &&',
'                                ((((f16d2 && (k >= 16)) || (k >= 32)) &&',
'                                  (k <= 2048) && ((k & 7) == 0)) ||',
'                                 ((dtype_x == ge::DT_FLOAT) && (d == 2) && (n <= 8192) &&',
'                                  (k >= 9) && (k <= 31))) &&',
'                                (r > 0.0f) && (r * r <= 3.402823466e38f);',
])
NEW = NL.join([
'        //   [v2114] c6 真身臂：D=2 且 fp32 且 3 <= k <= 63（与 kernel 的 kAny 逐条同形）。',
'        //     kW_h 判据同步换成 (k & 3) != 0：真身臂里 k%4!=0 一律走补位（rst=roundup8(k)）；',
'        //     对 fp16 / D=3 是恒等变换（它们准入的 k 全是 8 的倍数）。',
'        const bool kW_h = ((k & 3) != 0);',
'        const bool kAny_h = (dtype_x == ge::DT_FLOAT) && (d == 2) && (k >= 3) && (k <= 63);',
'        const bool f16d2 = (dtype_x == ge::DT_FLOAT16) && (d == 2);',
'        const bool csr_shaped = (SMALL_US == 0u) && (bx <= 1u) && (by <= 1u) &&',
'                                ((d == 2) || (d == 3)) && (num_cores_aiv == 40) &&',
'                                (n >= (kAny_h ? 256 : 4096)) && (n <= 16777216) &&',
'                                (m >= (kW_h ? 1024 : 512)) &&',
'                                (m <= (kAny_h ? 163840 : 131072)) &&',
'                                ((kAny_h && (n <= 8192)) ||',
'                                 (((f16d2 && (k >= 16)) || (k >= 32)) &&',
'                                  (k <= 2048) && ((k & 7) == 0)) ||',
'                                 ((dtype_x == ge::DT_FLOAT) && (d == 2) && (n <= 8192) &&',
'                                  (k >= 9) && (k <= 31))) &&',
'                                (r > 0.0f) && (r * r <= 3.402823466e38f);',
])
if src.count(OLD) != 1:
    raise SystemExit('host block hit %d' % src.count(OLD))
src = src.replace(OLD, NEW)
open(hf,'wb').write(src.encode('utf-8'))
print('P5 host ok bytes=%d' % len(src.encode('utf-8')))
