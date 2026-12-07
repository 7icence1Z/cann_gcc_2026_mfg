# -*- coding: utf-8 -*-
"""build/c4ops/site_probe.py —— 给 c4 的 UB 标量访问（LocalTensor::GetValue/SetValue）做**调用点分桶**。

只读探针：不改 `ops/radius/**`、不改 `build/` 里任何既有脚本、不改 shim 文件。
做法：把 `laneprobe.patch_shim()` 产出的 **shim 文本字符串**在内存里再打三个补丁
  (1) 在 `struct LocalTensor {` 前插入 `site_rec()` + 固定容量计数表（`__atomic` 自旋锁，无 include 依赖）；
  (2) `GetValue` 加 `__attribute__((noinline))` 并记 `__builtin_return_address(0)`（noinline 是必须的，
      否则 -O2 内联后拿到的是外层函数的返回地址，不是调用点）；
  (3) `SetValue` 同上。
然后生成 TU（含 `-g`）→ 跑一次 c4（bn=40）→ 收集 `{地址: 次数}` → `addr2line` 落到生成 TU 的行号
→ 用**原文匹配**把 TU 行号翻回 `radius.cpp` 行号（TU 是拼接文件，行号与源文件不对齐）。

产物：
  build/c4ops/site_raw_v2442-c4ops.txt   —— 原始 dump（SITE 行 + addr2line 结果 + 文本匹配候选）
  build/c4ops/SITE_ROWS.txt              —— 规整后的 `次数/查询 占比 TU行 radius行 文本`
"""

import io
import os
import re
import subprocess
import sys
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
sys.path.insert(0, os.path.join(ROOT, 'build'))

import run_suite as RS     # noqa: E402
import laneprobe as LP     # noqa: E402
import c4ops_probe as CP   # noqa: E402

ab = RS.ab
sys.path.insert(0, os.path.join(ROOT, 'build', 'c4ops'))

PKG = 'v2442-c4ops'
BN = 40
OUTD = os.path.join(ROOT, 'build', 'c4ops')

# ---- (1) 计数器 + 锁：不依赖任何头文件 -------------------------------------
SITE_DEF = r'''
// ===== build/c4ops/site_probe.py 注入：调用点分桶（只读探针） =====
struct SiteTally {
    static const int CAP = 400;
    unsigned long long addr[CAP];
    unsigned long long cnt[CAP];
    int n;
    int lock;
    SiteTally() : n(0), lock(0) {}
    inline void add(void* p, int kind) {
        const unsigned long long a = (((unsigned long long)p) << 2) | (unsigned long long)kind;
        while (__atomic_exchange_n(&lock, 1, __ATOMIC_ACQ_REL)) { }
        int i = 0;
        for (; i < n; ++i) { if (addr[i] == a) { break; } }
        if (i == n) { if (n < CAP) { addr[n] = a; cnt[n] = 0; ++n; } else { i = CAP - 1; } }
        ++cnt[i];
        __atomic_store_n(&lock, 0, __ATOMIC_RELEASE);
    }
};
static SiteTally g_siteTally642;
static inline void site_rec(void* ra, int kind) { g_siteTally642.add(ra, kind); }
'''

G_OLD = 'T GetValue(uint32_t i) const { ++g_n_get; ++t_n_scal; return p[i]; }'
G_NEW = ('__attribute__((noinline)) T GetValue(uint32_t i) const '
         '{ ++g_n_get; ++t_n_scal; site_rec(__builtin_return_address(0), 1); return p[i]; }')
S_OLD = 'void SetValue(uint32_t i, T v) { ++g_n_set; ++t_n_scal; p[i] = v; }'
S_NEW = ('__attribute__((noinline)) void SetValue(uint32_t i, T v) '
         '{ ++g_n_set; ++t_n_scal; site_rec(__builtin_return_address(0), 2); p[i] = v; }')

SITE_DUMP = (
    '\nnamespace { struct SiteDump { ~SiteDump() {\n'
    '    unsigned long long tot = 0;\n'
    '    fprintf(stderr, "SITEBEGIN\\n");\n'
    '    for (int i = 0; i < g_siteTally642.n; ++i) {\n'
    '        tot += g_siteTally642.cnt[i];\n'
    '        fprintf(stderr, "SITE 0x%llx %d %llu\\n",\n'
    '            (unsigned long long)(g_siteTally642.addr[i] >> 2),\n'
    '            (int)(g_siteTally642.addr[i] & 3ull), g_siteTally642.cnt[i]);\n'
    '    }\n'
    '    fprintf(stderr, "SITETOT %llu %d\\n", tot, g_siteTally642.n);\n'
    '    fprintf(stderr, "SITEBASE 0x%llx\\n", (unsigned long long)(void*)&g_siteTally642);\n'
    '    fflush(stderr);\n'
    '} } g_site_dump; }\n')


def patch_site(sb):
    anc = 'template <typename T>\nstruct LocalTensor {'
    assert sb.count(anc) == 1, 'LocalTensor 锚点（必须插在 template 行之前）'
    sb = sb.replace(anc, SITE_DEF + '\n' + anc)
    for old, new in ((G_OLD, G_NEW), (S_OLD, S_NEW)):
        assert sb.count(old) == 1, 'ORIG 未命中/' + old[:40]
        sb = sb.replace(old, new)
    return sb


def build_exe(pkg, sb, st):
    """与 CP.build_exe 同一套 parts 组合，唯一差别 = 多一个 `-g`（addr2line 需要行号表）。"""
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in RS.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX: %s' % old[:60]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    for old, new in RS.INJ:
        n = core.count(old)
        assert n == 1, '插桩锚点命中 %d 次: %s' % (n, old[:70])
        core = core.replace(old, new)
    parts = [
        '// auto (build/c4ops/site_probe.py)  pkg=%s' % pkg,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        CP.DECL, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1', sb, st, CP.HOOK,
        'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1', '#define RADIUS_PROBE 1',
        core, RS.RUNTIME, drv + CP.DUMP + SITE_DUMP,
    ]
    tu = os.path.join(RS.OUTD, '_tu_site_%s.cpp' % pkg)
    exe = os.path.join(RS.OUTD, '_site_%s.exe' % pkg)
    os.makedirs(RS.OUTD, exist_ok=True)
    io.open(tu, 'w', encoding='utf-8', newline='\n').write('\n'.join(parts))
    r = subprocess.run([ab.GXX, '-O2', '-g', '-std=c++17', '-w', '-pthread', tu, '-o', exe],
                       capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stderr[-6000:])
        raise SystemExit('compile failed')
    print('[build] %s  (%d B)' % (exe, os.path.getsize(exe)))
    return exe, tu


def sym_addr(exe, name):
    r = subprocess.run([os.path.join(os.path.dirname(ab.GXX), 'nm.exe'), '-C', exe],
                       capture_output=True, text=True)
    for ln in (r.stdout or '').split('\n'):
        p = ln.split()
        if len(p) >= 2 and name in p[-1]:
            try:
                return int(p[0], 16)
            except ValueError:
                continue
    return None


def map_addr(exe, tu, addrs, delta):
    """addr2line(VMA=运行时地址-delta) -> TU 行号 -> 文本 -> radius.cpp 行号。"""
    src = io.open(os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp'),
                  encoding='utf-8').read().split('\n')
    index = {}
    for i, ln in enumerate(src):
        t = ln.strip()
        if len(t) >= 12:
            index.setdefault(t, []).append(i + 1)
    tu_lines = io.open(tu, encoding='utf-8').read().split('\n')
    rows = []
    for a, kd, c in addrs:
        hit = None
        for probe in (a - delta, a - delta - 1):
            r = subprocess.run([os.path.join(os.path.dirname(ab.GXX), 'addr2line.exe'),
                                '-e', exe, '-f', '-C', '0x%x' % probe],
                               capture_output=True, text=True)
            txt = (r.stdout or '').strip().split('\n')
            if len(txt) >= 2 and txt[1] and '?' not in txt[1]:
                m = re.search(r':(\d+)$', txt[1])
                if m:
                    hit = (txt[0], int(m.group(1)))
                    break
        if hit is None:
            rows.append((c, kd, a, '?', 0, '', []))
            continue
        fn, lin = hit
        tl = tu_lines[lin - 1].strip() if 0 < lin <= len(tu_lines) else ''
        cands = index.get(tl, [])
        rows.append((c, kd, a, fn, lin, tl, cands))
    return rows


def main():
    sb, st = LP.patch_shim()
    sb, st = CP.patch_local(sb, st)    # 复用父包的 thread_local 镜像（HOOK 依赖它们）
    sb = patch_site(sb)
    exe, tu = build_exe(PKG, sb, st)
    if not os.path.exists(tu):
        raise SystemExit('TU 缺: %s' % tu)
    nm, n, m, d, k, r, dt, ign, same, _us = CP.CASES[0]
    c = ab.case_of(nm, n, m, d, k, r, ign=bool(ign), dtype=dt,
                   seed=(zlib.crc32(nm.encode('utf-8')) & 0xFFFF) + 7,
                   same=same, bx=1, by=1, half=400)[1]
    out = os.path.join(RS.OUTD, 'site_%s.txt' % nm)
    raw2, err = ab.run(exe, c, out, BN)
    ok, msg, det = RS.cmp_gold(raw2, c) if raw2 is not None else (False, 'CRASH', '')
    addrs, tot, nsit = [], 0, 0
    rtsym = 0
    for ln in (err or '').split('\n'):
        if ln.startswith('SITE '):
            p = ln[5:].split()
            addrs.append((int(p[0], 16), int(p[1]), int(p[2])))
        elif ln.startswith('SITEBASE '):
            rtsym = int(ln[9:].strip(), 16)
        elif ln.startswith('SITETOT '):
            p = ln[7:].split()
            tot, nsit = int(p[0]), int(p[1])
    addrs.sort(key=lambda x: -x[2])
    print('[run] ok=%s  (%s)  SITETOT=%d  sites=%d' % ('PASS' if ok else 'FAIL', det, tot, nsit))
    nsym = sym_addr(exe, 'g_siteTally642')
    if nsym is None or rtsym == 0:
        raise SystemExit('无法定位符号 g_siteTally642（nm/运行时）')
    delta = rtsym - nsym
    print('[sym] runtime=0x%x  static=0x%x  delta(ASLR)=0x%x' % (rtsym, nsym, delta))
    rows = map_addr(exe, tu, addrs, delta)
    nq_per_core = m / float(BN)
    lines = []
    lines.append('# sxite raw dump  c4 bn=%d  ok=%s  SITETOT=%d  sites=%d  nq/core=%.1f'
                 % (BN, 'PASS' if ok else 'FAIL', tot, nsit, nq_per_core))
    lines.append('# 每核次数 = 全局次数 / %d；每查询 = 每核 / %.1f' % (BN, nq_per_core))
    for c_, kd, a, fn, lin, tl, cands in rows:
        lines.append('SITE 0x%012x %s %9d  %7.1f/核  %6.2f/查询  %5.2f%%  TU:%d  R:%s  | %s'
                     % (a, 'SET' if kd == 2 else 'GET', c_, c_ / float(BN), c_ / float(BN) / nq_per_core,
                        100.0 * c_ / max(1, tot), lin, ','.join(str(x) for x in cands[:6]), tl[:90]))
    txt = '\n'.join(lines) + '\n'
    io.open(os.path.join(OUTD, 'site_raw_%s.txt' % PKG), 'w', encoding='utf-8', newline='\n').write(txt)
    io.open(os.path.join(OUTD, 'SITE_ROWS.txt'), 'w', encoding='utf-8', newline='\n').write(txt)
    print(txt)


if __name__ == '__main__':
    main()
