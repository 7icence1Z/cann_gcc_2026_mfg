# -*- coding: utf-8 -*-
# =====================================================================
# [v2000 私有探针]  只为一件事存在：**证明 `Tb = 8` 批量 512 档真的执行了**。
#   与 build/v1994_tb4/tb4_probe.py 同构（同一套 ab2dt 生成器 / shim / 对齐版驱动
#   drv_tb4.cpp），只是把批宽从 4 翻到 8、并把计数器拆成 8 批 / 4 批（尾组）两路：
#     ① `g_tb8_per[bid][0]` 进 `RadiusUbDirect`（分区非空）
#     ② `g_tb8_per[bid][1]` 满批 `for (; qb + 8 <= gn; qb += 8)` 的**进体次数**
#     ③ `g_tb8_per[bid][2]` 其中**在 512 档整批命中**的查询数（被主路 `continue` 跳过的）
#     ④ `g_tb8_per[bid][3]` 主路逐查询阶梯**真正执行**的查询数
#     ⑤ `g_tb8_per[bid][4]` 尾组 `Tb = 4` 循环的进体次数（只有 `gn % 8 >= 4` 才 >0）
#     ⑥ `g_tb8_per[bid][5]` 尾组 4 批的命中数
#   恒等式检查：`hit8 + hit4 + one == 本轮处理查询总数`，且 `batch8 > 0` 才叫机制兑现。
#   全部按 `a.bid` 分核记账（`bn = 40` = 判题拓扑），退出时 dump 逐核读数。
#
# 用法: python -B build\v2000_tb8\tb8_probe.py [pkg]
# =====================================================================
import importlib.util, io, os, subprocess, sys, zlib
sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
OUTD = os.path.dirname(os.path.abspath(__file__))
DRV_DIR = os.path.join(ROOT, 'build', 'v1978_all8')
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2000-c6-tb8'
GXX = r'C:\mingw64\bin\g++.exe'
DRV = os.path.join(ROOT, 'build', 'v1994_tb4', 'drv_tb4.cpp')   # 64 B 对齐版驱动

spec = importlib.util.spec_from_file_location('ab', os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py'))
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
REF = ab.REF

KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')

# (name, n, m, d, k, r, dtype, ign, same, half, small, mode, off8)
#   全部 shape 必须过 `RadiusUbDirect` 的 fail-closed 全套门（否则是空炮）：
#     n∈[512,8192]、k∈[1,32]、`k%8!=0`、单批、!ignSame、**E=m·k 是 8 的倍数**（o1 的 64 B 对齐）、
#     off8=0 ⇒ 驱动把 x/y/out 都搬到 alignas(64) 静态缓冲 ⇒ `(kk8!=kk) && (p0|p1)&63==0` 那道闸能过。
CASES = [
    # 混合档（512 档命中约一半 → 同时走批量快路与主路补算）；m=2048/bn=40 ⇒ 每核 ~51 条
    # ⇒ 满组 gn=16 出现 3 次 ⇒ `Tb=8` 每满组**正好 2 批**
    ('tb8-n512-k10',   512,  2048, 2, 10, 0.90, 'f32', False, False, 10, 0, 'A', 0),
    # 大 alN（8192=满长）+ 稠密云 ⇒ 512 档也大量命中
    ('tb8-n8192-k20de', 8192, 600, 2, 20, 2.50, 'f32', False, False, 10, 0, 'A', 0),
    # 大 alN + 稀疏云 ⇒ 512 档**零命中**，证明"未命中者回落主路"逐槽正确
    ('tb8-n8192-k20sp', 8192, 600, 2, 20, 0.35, 'f32', False, False, 10, 0, 'A', 0),
    # 结构模式：40 核 × 2 轮，检查无洞 / 无跨核撕裂
    ('tb8-n1024-k15B', 1024, 1000, 2, 15, 0.60, 'f32', False, False, 10, 0, 'B', 0),
    # k=7（`kk8 != kk` 的 64 B 对齐支）+ 满组 ⇒ 尾组 `Tb=4` 与满批 `Tb=8` **同一次运行内都跑**
    ('tb8-n4097-k7',   4097,  672, 2,  7, 0.55, 'f32', False, False, 10, 0, 'A', 0),
]

with io.open(os.path.join(ROOT, 'build', 'research', '2dtile', 'shim2dt.h'), encoding='utf-8') as f:
    shim = f.read()
with io.open(KERNEL, encoding='utf-8', newline='') as f:
    ksrc = f.read().replace('HardEvent::MTE2_S', 'HardEvent::MTE2_V')

# ---- 注入（锚点都是本包独有的、ASCII 纯文本） ----
inj = [
    # ① 8 批循环进体
    ('for (; qb + 8 <= gn; qb += 8) {\n            float y0v[8], y1v[8];',
     'for (; qb + 8 <= gn; qb += 8) {\n            float y0v[8], y1v[8];\n'
     '            ++g_tb8_per[(int)a.bid][1];'),
    # ② 8 批命中
    ('fastMask |= (bmask << (uint32_t)qb);',
     'fastMask |= (bmask << (uint32_t)qb);\n'
     '            g_tb8_per[(int)a.bid][2] += (long long)__builtin_popcount(bmask);'),
    # ③ 主路逐查询
    ('if (((fastMask >> (uint32_t)qq) & 1u) != 0u) { continue; }\n            const int64_t qi = qg + qq;',
     'if (((fastMask >> (uint32_t)qq) & 1u) != 0u) { continue; }\n'
     '            const int64_t qi = qg + qq;\n'
     '            ++g_tb8_per[(int)a.bid][3];'),
    # ④ 尾组 4 批进体 + 命中
    ('for (; qb + 4 <= gn; qb += 4) {\n            float y0v[4], y1v[4];',
     'for (; qb + 4 <= gn; qb += 4) {\n            float y0v[4], y1v[4];\n'
     '            ++g_tb8_per[(int)a.bid][4];'),
    ('fastMask |= (bmask4 << (uint32_t)qb);',
     'fastMask |= (bmask4 << (uint32_t)qb);\n'
     '            g_tb8_per[(int)a.bid][5] += (long long)__builtin_popcount(bmask4);'),
    # ⑤ 进 `RadiusUbDirect`
    ('if (q1 <= q0) { return true; }\n    const int64_t nq = q1 - q0;',
     'if (q1 <= q0) { return true; }\n    const int64_t nq = q1 - q0;\n'
     '    ++g_tb8_per[(int)a.bid][0];'),
]
for old, new in inj:
    assert ksrc.count(old) == 1, ('anchor 不唯一/未找到: %r -> %d' % (old[:48], ksrc.count(old)))
    ksrc = ksrc.replace(old, new)

kpath = os.path.join(OUTD, '_k_%s_probe.cpp' % PKG)
with io.open(kpath, 'w', encoding='utf-8', newline='\n') as f:
    f.write(ksrc)

COUNTERS = r'''
struct Tb8Dump {
    ~Tb8Dump() {
        fprintf(stderr, "[TB8] per-core: bid enter b8 h8 one b4 h4\n");
        long long eb = 0, b8 = 0, h8 = 0, on = 0, b4 = 0, h4 = 0;
        for (int i = 0; i < 128; ++i) {
            const long long e = g_tb8_per[i][0], x8 = g_tb8_per[i][1], y8 = g_tb8_per[i][2],
                            o = g_tb8_per[i][3], x4 = g_tb8_per[i][4], y4 = g_tb8_per[i][5];
            if (e == 0 && x8 == 0 && y8 == 0 && o == 0 && x4 == 0 && y4 == 0) { continue; }
            fprintf(stderr, "[TB8] %3d %5lld %6lld %5lld %6lld %6lld %5lld\n", i, e, x8, y8, o, x4, y4);
            eb += e; b8 += x8; h8 += y8; on += o; b4 += x4; h4 += y4;
        }
        fprintf(stderr, "[TB8] SUM enter=%lld batch8=%lld hit8=%lld one=%lld batch4=%lld hit4=%lld hitall=%lld hit+one=%lld\n",
                eb, b8, h8, on, b4, h4, h8 + h4, h8 + h4 + on);
    }
};
static Tb8Dump g_tb8_dump;
'''

tu = os.path.join(OUTD, '_tu_%s_probe.cpp' % PKG)
parts = [ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
         '#ifndef FPGATE_LAND\n#define FPGATE_LAND 8\n#endif',
         shim, 'using namespace AscendC;\n', '#define RADIUS_HAVE_VEC 1\n',
         'static long long g_tb8_per[128][8];\n',
         f'#include "{kpath.replace(chr(92), "/")}"\n',
         f'#include "{DRV.replace(chr(92), "/")}"\n',
         COUNTERS]
with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
    f.write('\n'.join(parts))
exe = os.path.join(OUTD, '_probe_%s.exe' % PKG)
p = subprocess.run([GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu,
                    '-I', os.path.join(DRV_DIR, 'inc'),
                    '-I', os.path.join(ROOT, 'tools'),
                    '-I', os.path.join(ROOT, 'build', 'research', '2dtile'),
                    '-I', os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel')],
                   capture_output=True, text=True, encoding='utf-8', errors='replace')
if p.returncode != 0:
    print(p.stdout, p.stderr)
    sys.exit(1)
print('COMPILE OK')

bad = 0
for (name, n, m, d, k, r, dt, ign, same, half, small, mode, off8) in CASES:
    seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 17
    _, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed, same=same, half=half)
    cpath = os.path.join(OUTD, '_c_%s.txt' % name)
    opath = os.path.join(OUTD, '_o_%s.txt' % name)
    REF.dump_case(c, cpath)
    p = subprocess.run([exe, cpath, opath, '40', str(small), mode, str(off8)],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    got = REF.load_out(opath) if p.returncode == 0 else None
    exp = REF.golden(c, {'excl': 'attr'})
    hits = int((exp[0] >= 0).sum())
    diff = int((got != exp).sum()) if got is not None else -1
    nz = int((got == -123456789).sum()) if got is not None else -1
    line = ''
    for ln in p.stderr.splitlines():
        if '[TB8] SUM ' in ln:
            line = ln.strip()
    kv = {}
    for tok in line.replace('[TB8] SUM ', '').split():
        if '=' in tok:
            a, b = tok.split('=', 1)
            kv[a] = int(b)
    ok = (p.returncode == 0 and diff == 0 and nz == 0 and hits > 0)
    print('  %-18s mode=%s hits=%-6d diff=%-4d miss=%-4d rc=%d %s'
          % (name, mode, hits, diff, nz, p.returncode, 'PASS' if ok else 'FAIL'))
    print('     %s' % line)
    print('     batch8>0? %s   hit8=%d  hit4=%d  hit+one=%d'
          % ('YES' if kv.get('batch8', 0) > 0 else 'NO',
             kv.get('hit8', 0), kv.get('hit4', 0), kv.get('hit+one', -1)))
    if not ok:
        bad += 1
    if mode == 'B':
        for ln in p.stderr.splitlines():
            if ln.startswith('STRUCT '):
                print('     ' + ln.strip())
        if '洞o0=0 洞o1=0' not in p.stderr or '值冲突=0' not in p.stderr:
            print('     !! 结构检查未全绿')
            bad += 1
        # mode B 每核跑两轮 ⇒ 计数是 2×
        if kv.get('batch8', 0) <= 0 and kv.get('batch4', 0) <= 0:
            print('     !! 空炮：批量预扫未生效')
            bad += 1
        if kv.get('hit+one', -1) != 2 * m:
            print('     !! hit+one != 2m (%d)' % (2 * m))
            bad += 1
    else:
        # 非空炮判据：批量真跑 + `hit+one == m`（不漏处理任何查询）
        if kv.get('batch8', 0) <= 0:
            print('     !! 空炮：`Tb = 8` 满批预扫未生效')
            bad += 1
        if kv.get('hit+one', -1) != m:
            print('     !! hit+one != m (%d)' % m)
            bad += 1
        # 只有指定档才要求"512 档真命中"（稀疏档按设计零命中，见 NOTES）
        if 'de' in name and kv.get('hit8', 0) <= 0:
            print('     !! 稠密档应当有 512 档命中，实际 hit8=0')
            bad += 1
        if name.endswith('k10') and kv.get('hit8', 0) <= 0:
            print('     !! 混合档应当有 512 档命中，实际 hit8=0')
            bad += 1
print('RESULT(probe): %s (%d failed / %d)' % ('PASS' if bad == 0 else 'FAIL', bad, len(CASES)))
sys.exit(0 if bad == 0 else 1)
