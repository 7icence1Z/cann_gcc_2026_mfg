# -*- coding: utf-8 -*-
# =====================================================================
# [v1994 私有探针]  只为一件事存在：**证明 `Tb=4` 批量 512 档真的执行了**。
#   test_nonvac.py 只对拍输出 `diff==0`，而"批量预扫一次都没跑"也能 `diff==0`
#   （全部由逐查询主路兜住）⇒ 那是**空炮**。本脚本做 3 处文本注入计数器到 kernel 副本：
#     ① `g_tb4_batch`  批量预扫的 (核,组,4查询) 单元数（进 `qb` 循环体的次数）
#     ② `g_tb4_hit`    其中**在 512 档整批命中**的查询数（被主路 `continue` 跳过的）
#     ③ `g_tb4_one`    主路逐查询阶梯**真正执行**的查询数
#   恒等式检查：`hit + one == 本轮处理查询总数`，且 `hit > 0` 才叫机制兑现。
#   注入全部按 `a.bid` 分核记账（`g_tb4_per[bid][k]`），退出时 dump。
#
# 用法: python -B build\v1994_tb4\tb4_probe.py [pkg]
# =====================================================================
import importlib.util, io, os, subprocess, sys, zlib
sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
OUTD = os.path.dirname(os.path.abspath(__file__))
DRV_DIR = os.path.join(ROOT, 'build', 'v1978_all8')
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v1994-all8-c8-c6tb4'
GXX = r'C:\mingw64\bin\g++.exe'

spec = importlib.util.spec_from_file_location('ab', os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py'))
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
REF = ab.REF

KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')

# (name, n, m, d, k, r, dtype, ign, same, half, small, mode, off8)
#   全部 shape 必须过 `RadiusUbDirect` 的 fail-closed 全套门（否则是空炮）：
#     n∈[512,8192]、k∈[1,32]、`k%8!=0`、单批、!ignSame、**E=m·k 是 8 的倍数**（o1 的 64 B 对齐）。
CASES = [
    # 混合档（512 档命中约一半 → 同时走批量快路与主路补算）
    ('tb4-n512-k10',   512,  2048, 2, 10, 0.90, 'f32', False, False, 10, 0, 'A', 0),
    # 大 alN（8192=满长）+ 稠密云 ⇒ 512 档也大量命中
    ('tb4-n8192-k20de', 8192, 600, 2, 20, 2.50, 'f32', False, False, 10, 0, 'A', 0),
    # 大 alN + 稀疏云 ⇒ 512 档**零命中**，证明"未命中者回落主路"逐槽正确
    ('tb4-n8192-k20sp', 8192, 600, 2, 20, 0.35, 'f32', False, False, 10, 0, 'A', 0),
    # 结构模式：40 核 × 2 轮，检查无洞 / 无跨核撕裂
    ('tb4-n1024-k15B', 1024, 1000, 2, 15, 0.60, 'f32', False, False, 10, 0, 'B', 0),
]

with io.open(os.path.join(ROOT, 'build', 'research', '2dtile', 'shim2dt.h'), encoding='utf-8') as f:
    shim = f.read()
with io.open(KERNEL, encoding='utf-8', newline='') as f:
    ksrc = f.read().replace('HardEvent::MTE2_S', 'HardEvent::MTE2_V')

# ---- 3 处注入（锚点都是本包独有的、ASCII 纯文本） ----
inj = [
    ('for (int64_t qb = 0; qb + 4 <= gn; qb += 4) {\n            float y0v[4], y1v[4];',
     'for (int64_t qb = 0; qb + 4 <= gn; qb += 4) {\n            float y0v[4], y1v[4];\n'
     '            ++g_tb4_per[(int)a.bid][1];'),
    ('fastMask |= (bmask << (uint32_t)qb);',
     'fastMask |= (bmask << (uint32_t)qb);\n'
     '            g_tb4_per[(int)a.bid][2] += (long long)__builtin_popcount(bmask);'),
    ('if (((fastMask >> (uint32_t)qq) & 1u) != 0u) { continue; }\n            const int64_t qi = qg + qq;',
     'if (((fastMask >> (uint32_t)qq) & 1u) != 0u) { continue; }\n'
     '            const int64_t qi = qg + qq;\n'
     '            ++g_tb4_per[(int)a.bid][3];'),
    ('if (q1 <= q0) { return true; }\n    const int64_t nq = q1 - q0;',
     'if (q1 <= q0) { return true; }\n    const int64_t nq = q1 - q0;\n'
     '    ++g_tb4_per[(int)a.bid][0];'),
]
for old, new in inj:
    assert ksrc.count(old) == 1, ('anchor 不唯一/未找到: %r -> %d' % (old[:40], ksrc.count(old)))
    ksrc = ksrc.replace(old, new)

kpath = os.path.join(OUTD, '_k_%s_probe.cpp' % PKG)
with io.open(kpath, 'w', encoding='utf-8', newline='\n') as f:
    f.write(ksrc)

COUNTERS = r'''
struct Tb4Dump {
    ~Tb4Dump() {
        fprintf(stderr, "[TB4] per-core: bid enter batch hit one\n");
        long long eb = 0, bh = 0, hi = 0, on = 0;
        for (int i = 0; i < 128; ++i) {
            const long long e = g_tb4_per[i][0], b = g_tb4_per[i][1],
                            h = g_tb4_per[i][2], o = g_tb4_per[i][3];
            if (e == 0 && b == 0 && h == 0 && o == 0) { continue; }
            fprintf(stderr, "[TB4] %3d %5lld %6lld %5lld %6lld\n", i, e, b, h, o);
            eb += e; bh += b; hi += h; on += o;
        }
        fprintf(stderr, "[TB4] SUM enter=%lld batch=%lld hit=%lld one=%lld hit+one=%lld gmsk=%lld\n",
                eb, bh, hi, on, hi + on, (long long)g_n_gmsk);
    }
};
static Tb4Dump g_tb4_dump;
'''

drv = os.path.join(OUTD, 'drv_tb4.cpp')   # 对齐版驱动（见 mk_drv_tb4.py）
tu = os.path.join(OUTD, '_tu_%s_probe.cpp' % PKG)
parts = [ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
         '#ifndef FPGATE_LAND\n#define FPGATE_LAND 8\n#endif',
         shim, 'using namespace AscendC;\n', '#define RADIUS_HAVE_VEC 1\n',
         'static long long g_tb4_per[128][4];\n',
         f'#include "{kpath.replace(chr(92), "/")}"\n',
         f'#include "{drv.replace(chr(92), "/")}"\n',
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
    diff = int((got != exp).sum()) if got is not None else -1
    # 抓 [TB4] SUM 行
    line = ''
    for ln in p.stderr.splitlines():
        if '[TB4] SUM ' in ln:
            line = ln.strip()
    kv = {}
    for tok in line.replace('[TB4] SUM ', '').split():
        if '=' in tok:
            a, b = tok.split('=', 1)
            kv[a] = int(b)
    ok = (p.returncode == 0 and diff == 0)
    print('  %-18s mode=%s diff=%-4d rc=%d %s' % (name, mode, diff, p.returncode, 'PASS' if ok else 'FAIL'))
    print('     %s' % line)
    print('     hit>0? %s   batch>0? %s   hit+one=%d' %
          ('YES' if kv.get('hit', 0) > 0 else 'NO',
           'YES' if kv.get('batch', 0) > 0 else 'NO', kv.get('hit+one', -1)))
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
        if kv.get('batch', 0) <= 0:
            print('     !! 空炮：批量预扫未生效')
            bad += 1
        if kv.get('hit+one', -1) != 2 * m:
            print('     !! hit+one != 2m (%d)' % (2 * m))
            bad += 1
    else:
        # 非空炮判据：批量真跑 + `hit+one == m`（不漏处理任何查询）
        if kv.get('batch', 0) <= 0:
            print('     !! 空炮：批量预扫未生效')
            bad += 1
        if kv.get('hit+one', -1) != m:
            print('     !! hit+one != m (%d)' % m)
            bad += 1
        # 只有指定档才要求"512 档真命中"（稀疏档按设计零命中，见 NOTES）
        if 'de' in name and kv.get('hit', 0) <= 0:
            print('     !! 稠密档应当有 512 档命中，实际 hit=0')
            bad += 1
        if name.endswith('k10') and kv.get('hit', 0) <= 0:
            print('     !! 混合档应当有 512 档命中，实际 hit=0')
            bad += 1
print('RESULT(probe): %s (%d failed / %d)' % ('PASS' if bad == 0 else 'FAIL', bad, len(CASES)))
sys.exit(0 if bad == 0 else 1)
