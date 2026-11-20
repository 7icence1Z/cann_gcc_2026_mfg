# -*- coding: utf-8 -*-
"""单用例调试驱动：把包内核拷进临时 TU、插 fprintf 探针、只跑一个用例的 B 列。

用法: python -B build\\_dbg_pack.py <pkg> <case-name>

⚠️ 探针落在 `#define RP_FLUSH()` 宏体里 ⇒ 每插入行**必须带行尾 `\\`**（否则宏被截断）。
   统一用 `ins()`：整行插入（插在某条完整语句之前），除最后一行外都续行。
"""
import importlib.util
import io
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')
spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

PKG = sys.argv[1]
CASE = sys.argv[2]
OUTD = os.path.join(HERE, 'research', '2dtile', '_suite')
os.makedirs(OUTD, exist_ok=True)
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')

src = io.open(os.path.join(HERE, '_suite_vec.py'), encoding='utf-8').read()
i0 = src.index('CASES = [')
i1 = src.index(']', src.index('packofl-d2-n4097'))
CS = {}
exec(src[i0:i1 + 1], CS)
c = CS['CASES'][[x[0] for x in CS['CASES']].index(CASE)]

core = ab.SIM.extract_core(KERNEL)


def ins(core, anchor, lines, once=True):
    """把 lines 作为整行块插到含 anchor 的那一行之前；除末行外每行补 `\\` 续行。"""
    body = '\n'.join(l + ' \\' for l in lines[:-1] + [lines[-1]])
    assert core.count(anchor) == 1, (anchor, core.count(anchor))
    return core.replace(anchor, body + '\n' + anchor)


# ① 打包后
core = ins(core, '                    if (cw == 0u) { continue; }', [
    'fprintf(stderr, "PKB q=%d nvu=%d al=%d cw=%u pnseg=%u\\n",',
    '        (int)q, (int)nvu, (int)al, cw, pnseg);'])
# ② 冲刷入口
core = ins(core, '        if (fnh > (int64_t)NB) { fnh = (int64_t)NB; }', [
    'fprintf(stderr, "FLH pnseg=%u rale=%u fnh=%d\\n", pnseg, rale, (int)fnh);'])
# ③ 每个命中
core = ins(core, '            int64_t fc = (int64_t)qct.GetValue((uint32_t)fq);', [
    'fprintf(stderr, "  HIT fr=%d fi2=%d fsg=%u lane=%d fof=%d fq=%d fg=%d pj=%u\\n",',
    '        (int)fr, (int)fi2, fsg, (int)(fi2 - ((int64_t)fsg << 7)), (int)fof,',
    '        (int)fq, (int)fg, (uint32_t)pj.GetValue((uint32_t)fi2));'])
# ④ 掩码自检 + sel 原始值
core = ins(core, '        int64_t fnh = (int64_t)fsv;', [
    'uint32_t pcn = 0u;                                                                  ',
    'for (uint32_t pw = 0; pw < 64u; ++pw) {                                              ',
    '    pcn += (uint32_t)__builtin_popcount((uint32_t)mk8.ReinterpretCast<uint32_t>().GetValue(pw)); }',
    'fprintf(stderr, "MSK rale=%u fsv=%d popcount64w=%u\\n", rale, (int)fsv, pcn);        ',
    'uint32_t pdone = 0u;                                                                 ',
    'for (uint32_t pw = 0; pw < 64u && pdone < 6u; ++pw) {                                ',
    '    uint32_t mwv = (uint32_t)mk8.ReinterpretCast<uint32_t>().GetValue(pw);           ',
    '    for (uint32_t pb = 0; pb < 32u && pdone < 6u; ++pb) {                            ',
    '        uint32_t ln = (pw << 5) + pb;                                                 ',
    '        if (((mwv >> pb) & 1u) != 0u && ln >= 1024u) {                               ',
    '            fprintf(stderr, "  HI ln=%u px0=%.6g px1=%.6g d2=%.6g\\n", ln,             ',
    '                (double)px0.GetValue(ln), (double)px1.GetValue(ln), (double)d2.GetValue(ln));',
    '            ++pdone; } } }'])

with io.open(ab.SHIM, encoding='utf-8') as f:
    shim = f.read()
with io.open(ab.DRV, encoding='utf-8') as f:
    drv = f.read()
drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
parts = ['// dbg', '#include <cstdio>', ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim,
         'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1', core, drv]
tu = os.path.join(OUTD, '_tu_dbg.cpp')
io.open(tu, 'w', encoding='utf-8', newline='\n').write('\n'.join(parts))
exe = os.path.join(OUTD, '_dbg.exe')
p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                   capture_output=True, text=True, encoding='utf-8', errors='replace')
if p.returncode != 0:
    sys.stderr.write((p.stdout or '') + (p.stderr or ''))
    raise SystemExit('编译失败')

name, n, m, d, k, r, dt, ign, same, half = c
seed = (hash(name) & 0xFFFF) + 7
_nm, case = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed, same=same, half=half)
out = os.path.join(OUTD, '_dbg.out.txt')
cpath = os.path.join(OUTD, '_dbg.case')
ab.REF.dump_case(case, cpath)
q = subprocess.run([exe, cpath, out, '1', '1', '0', '0', '0'],
                   capture_output=True, text=True, encoding='utf-8', errors='replace')
print('rc=%d' % q.returncode)
print((q.stderr or '')[:20000])
