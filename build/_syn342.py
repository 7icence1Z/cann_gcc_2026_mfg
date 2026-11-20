# -*- coding: utf-8 -*-
"""v342 向量段的**只编译不链接**语法体检（pre_submit 的 S1–S6 对本段无感）。

复用 g1 的 2dtile 仪器（shim2dt.h + ab2dt.compose 的同一套零件），但用 `-c`：
链接期的未定义符号不算错，只有**语法/类型**错才会 returncode != 0。
"""
import io, os, sys, subprocess
sys.stdout.reconfigure(encoding='utf-8')
HERE = r'D:\cann_gcc_2026_mfg\build\research\2dtile'
sys.path.insert(0, HERE)
import ab2dt as A  # noqa: E402

PKGS = [
    ('v342-densenb2048', r'D:\cann_gcc_2026_mfg\ops\radius\v342-densenb2048\op_kernel\radius.cpp'),
    ('v332-gridtile-fp32', r'D:\cann_gcc_2026_mfg\ops\radius\v332-gridtile-fp32\op_kernel\radius.cpp'),
    ('v350-noprobe1', r'D:\cann_gcc_2026_mfg\ops\radius\v350-noprobe1\op_kernel\radius.cpp'),
    ('v351-gm-inplace', r'D:\cann_gcc_2026_mfg\ops\radius\v351-gm-inplace\op_kernel\radius.cpp'),
    ('v352-maskword', r'D:\cann_gcc_2026_mfg\ops\radius\v352-maskword\op_kernel\radius.cpp'),
    ('v353-bigmk',    r'D:\cann_gcc_2026_mfg\ops\radius\v353-bigmk\op_kernel\radius.cpp'),
    ('v354-al256',    r'D:\cann_gcc_2026_mfg\ops\radius\v354-al256\op_kernel\radius.cpp'),
    ('v355-mkword-novec', r'D:\cann_gcc_2026_mfg\ops\radius\v355-mkword-novec\op_kernel\radius.cpp'),
    ('v356-vecsmoke',  r'D:\cann_gcc_2026_mfg\ops\radius\v356-vecsmoke\op_kernel\radius.cpp'),
    ('v357-boxskip',   r'D:\cann_gcc_2026_mfg\ops\radius\v357-boxskip\op_kernel\radius.cpp'),
    ('v358-gmask',     r'D:\cann_gcc_2026_mfg\ops\radius\v358-gmask\op_kernel\radius.cpp'),
    ('v359-vsflag',    r'D:\cann_gcc_2026_mfg\ops\radius\v359-vsflag\op_kernel\radius.cpp'),
    ('v360-lown',      r'D:\cann_gcc_2026_mfg\ops\radius\v360-lown\op_kernel\radius.cpp'),
 ('v361-fp16grid',  r'D:\cann_gcc_2026_mfg\ops\radius\v361-fp16grid\op_kernel\radius.cpp'),
    ('v362-ninsn',     r'D:\cann_gcc_2026_mfg\ops\radius\v362-ninsn\op_kernel\radius.cpp'),
 ('v363-wrapvec',   r'D:\cann_gcc_2026_mfg\ops\radius\v363-wrapvec\op_kernel\radius.cpp'),
 ('v364-wrapvec-half', r'D:\cann_gcc_2026_mfg\ops\radius\v364-wrapvec-half\op_kernel\radius.cpp'),
 ('v365-vtab',      r'D:\cann_gcc_2026_mfg\ops\radius\v365-vtab\op_kernel\radius.cpp'),
 ('v366-wrapall',   r'D:\cann_gcc_2026_mfg\ops\radius\v366-wrapall\op_kernel\radius.cpp'),
 ('v367-wrapfloor', r'D:\cann_gcc_2026_mfg\ops\radius\v367-wrapfloor\op_kernel\radius.cpp'),
 ('v368-bxone',     r'D:\cann_gcc_2026_mfg\ops\radius\v368-bxone\op_kernel\radius.cpp'),
]
shim = io.open(A.SHIM, encoding='utf-8').read()
drv = io.open(A.DRV, encoding='utf-8').read()
drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)

for tag, src in PKGS:
    assert os.path.exists(src), src
    core = A.SIM.extract_core(src)
    parts = [
        '// auto: build/_syn342.py :: %s' % tag,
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
    print('=== %-22s rc=%d  core=%d B  tu=%d B' % (tag, p.returncode, len(core), len('\n'.join(parts))))
    if p.returncode != 0:
        print(msg[:3000])
    else:
        errs = [l for l in msg.split('\n') if 'error' in l.lower()]
        print('   SYNTAX OK; 输出里的 error 行 = %d' % len(errs))
