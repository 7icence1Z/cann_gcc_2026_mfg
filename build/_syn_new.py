# -*- coding: utf-8 -*-
"""v371 / v372 的向量段「只编译不链接」语法体检（与 build/_syn342.py 同一套零件）。

为什么需要：hostsim 只抽 [CORE-BEGIN]..[CORE-END] 且**不定义** RADIUS_HAVE_VEC
⇒ pre_submit 的 S1–S6 对向量段完全无感。而 v372 的新代码**全部**在向量段里。
这里用 `-c` 编一个带 shim 的 TU：链接期未定义符号不算错，只有语法/类型错才 rc!=0。
注意：shim 是自写的，**shim 缺声明会误报**（那是假阳性）；rc=0 才有正面价值。
"""
import io
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = r'D:\cann_gcc_2026_mfg\build\research\2dtile'
sys.path.insert(0, HERE)
import ab2dt as A  # noqa: E402

PKGS = [
    ('v368-bxone',      r'D:\cann_gcc_2026_mfg\ops\radius\v368-bxone\op_kernel\radius.cpp'),
    ('v370-ixs',        r'D:\cann_gcc_2026_mfg\ops\radius\v370-ixs\op_kernel\radius.cpp'),
    ('v371-ixarith',    r'D:\cann_gcc_2026_mfg\ops\radius\v371-ixarith\op_kernel\radius.cpp'),
    ('v372-burstsink',  r'D:\cann_gcc_2026_mfg\ops\radius\v372-burstsink\op_kernel\radius.cpp'),
    ('v373-ntab',       r'D:\cann_gcc_2026_mfg\ops\radius\v373-ntab\op_kernel\radius.cpp'),
    ('v374-vecidx',     r'D:\cann_gcc_2026_mfg\ops\radius\v374-vecidx\op_kernel\radius.cpp'),
    ('v375-ixarith2',   r'D:\cann_gcc_2026_mfg\ops\radius\v375-ixarith2\op_kernel\radius.cpp'),
    ('v377-x0cut',      r'D:\cann_gcc_2026_mfg\ops\radius\v377-x0cut\op_kernel\radius.cpp'),
    ('v377b-x0cut2',     r'D:\cann_gcc_2026_mfg\ops\radius\v377b-x0cut2\op_kernel\radius.cpp'),
    ('v378-p6tail',     r'D:\cann_gcc_2026_mfg\ops\radius\v378-p6tail\op_kernel\radius.cpp'),
    ('v379-p6gate',     r'D:\cann_gcc_2026_mfg\ops\radius\v379-p6gate\op_kernel\radius.cpp'),
    ('v380-p6lazy',     r'D:\cann_gcc_2026_mfg\ops\radius\v380-p6lazy\op_kernel\radius.cpp'),
    ('v379-slim',       r'D:\cann_gcc_2026_mfg\ops\radius\v379-slim\op_kernel\radius.cpp'),
    ('v379-c3pack',     r'D:\cann_gcc_2026_mfg\ops\radius\v379-c3pack\op_kernel\radius.cpp'),
    ('v380-lown',       r'D:\\cann_gcc_2026_mfg\\ops\\radius\\v380-lown\\op_kernel\\radius.cpp'),
    ('v379-s3p',        r'D:\cann_gcc_2026_mfg\ops\radius\v379-s3p\op_kernel\radius.cpp'),
    ('v380-tabmerge',   r'D:\cann_gcc_2026_mfg\ops\radius\v380-tabmerge\op_kernel\radius.cpp'),
    ('v382-wsink',      r'D:\cann_gcc_2026_mfg\ops\radius\v382-wsink\op_kernel\radius.cpp'),
    ('v383-wsink2',     r'D:\cann_gcc_2026_mfg\ops\radius\v383-wsink2\op_kernel\radius.cpp'),
    ('v384-wsink3',     r'D:\cann_gcc_2026_mfg\ops\radius\v384-wsink3\op_kernel\radius.cpp'),
]
shim = io.open(A.SHIM, encoding='utf-8').read()
drv = io.open(A.DRV, encoding='utf-8').read()
drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)

fail = 0
for tag, src in PKGS:
    assert os.path.exists(src), src
    core = A.SIM.extract_core(src)
    parts = [
        '// auto: build/_syn_new.py :: %s' % tag,
        A.SIM.PRELUDE, A.SIM.HELPER, A.SIM.HALF_REF,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        '// default: LSB-first',
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        core, drv,
    ]
    tu = os.path.join(HERE, '_syn_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    p = subprocess.run([A.GXX, '-c', '-O0', '-std=c++17', '-w', '-ffp-contract=off',
                        '-o', os.path.join(HERE, '_syn_%s.o' % tag), tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    msg = ((p.stdout or '') + (p.stderr or '')).strip()
    print('=== %-16s rc=%d  core=%d B  tu=%d B' % (tag, p.returncode, len(core), len('\n'.join(parts))))
    if p.returncode != 0:
        fail += 1
        for l in msg.split('\n'):
            if 'error' in l.lower():
                print('    ' + l.strip()[:240])
        print('   --- 前 1200 字 ---')
        print(msg[:1200])
    else:
        errs = [l for l in msg.split('\n') if 'error' in l.lower()]
        print('   SYNTAX OK; 输出里的 error 行 = %d' % len(errs))
print('\nfail = %d / %d' % (fail, len(PKGS)))
