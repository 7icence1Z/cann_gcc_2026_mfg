# -*- coding: utf-8 -*-
# =====================================================================
# [v1840-c6bin3] **对齐陷阱层**：把真机的「32 B 写粒度 + 基址必须 32 B 对齐」两条法则
#   补进本地桩（`build/research/2dtile/shim2dt.h` 的 `GatherMask` 只写 `w` 个元素，模拟不出这两条
#   —— 这正是 AGENTS §4 第 1 条点名的盲点：v1830 本地 29/29 + 8/8 全绿，判题机 c6 `ACL 507015`）。
#
# 注入方式：**宏改名 + 包装函数**（不改冻结的 shim2dt.h / ab2dt.py）：
#   在 TU 的 `using namespace AscendC;` 之后插入
#       TrapGatherMask / TrapGather（先定义，内部调真实现）
#       #define GatherMask(...) TrapGatherMask(__VA_ARGS__)
#       #define Gather(...)     TrapGather(__VA_ARGS__)
#   包装函数做三件事：
#     ① **对齐断言**：`((uintptr_t)dst.p - (uintptr_t)g_vec_ub) % 32 == 0`，违反即 `TRAP ALIGN` + exit(3)；
#     ② **越界断言**：`dst + round_up8(w) ≤ g_vec_ub + 192 KB`，违反即 `TRAP BOUND`；
#     ③ **脏尾模拟**（`TRAP_JUNK=1`）：真机的 32 B 粒度写会把 `[w, round_up8(w))` 覆盖成实现定义的垃圾
#        ⇒ 这里按**最危险的值 0.0f**（位全 0 ⇒ 同时是点号 0）填进去。正确的实现必须靠"缝刷毒"免疫它。
#
# 三条预登记判据（**必须真跑出来**，不是论证）：
#   P1 `v1830-c6bin2` 在 TRAP_ALIGN=1 下 **必须崩**（`TRAP ALIGN`，exit 3）—— 复现判题机读数；
#   P2 `v1830-c6bin2` 在 TRAP_ALIGN=0/TRAP_JUNK=1 下 **必须答错**（脏尾假命中）—— 证明缝是真的会被覆盖；
#   P3 `v1840-c6bin3` 在 TRAP_ALIGN=1/TRAP_JUNK=1 下 **必须与"关陷阱"逐字节相同且无 TRAP** —— 证明修法成立。
#
# 用法：python -X utf8 -B build/v1840_align.py
# =====================================================================
import importlib.util
import io
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
sys.path.insert(0, os.path.join(ROOT, 'tools'))

try:
    sys.stdout.reconfigure(errors='replace')
except Exception:
    pass


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


AB = _load(os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py'), 'ab2dt')
SIM, GXX = AB.SIM, AB.GXX
SHIM, DRV = AB.SHIM, AB.DRV

OUTD = os.path.join(HERE, 'v1840_c6bin3')
NEW = os.path.join(ROOT, 'ops', 'radius', 'v1840-c6bin3')
OLD = os.path.join(ROOT, 'ops', 'radius', 'v1830-c6bin2')
BASE = os.path.join(ROOT, 'ops', 'radius', 'v1801-c6lean')
LOG = []

TRAP = r'''
// ===================== 对齐陷阱层（本地桩专用；真机不存在）=====================
extern "C" void exit(int);
static long long g_trap_align = 0;
static long long g_trap_bound = 0;
static const int  TRAP_ALIGN  = %(align)d;
static const int  TRAP_JUNK   = %(junk)d;
static const char *g_trap_case = "%(tag)s";

static inline unsigned long long TrapOff(const void *p) {
    return (unsigned long long)((const unsigned char *)p - (const unsigned char *)AscendC::g_vec_ub);
}
static void TrapFail(const char *what, const void *p, unsigned long long w) {
    if (what[6] == 'A') { ++g_trap_align; } else { ++g_trap_bound; }
    fprintf(stderr, "TRAP %%s case=%%s off=%%llu w=%%llu\\n", what, g_trap_case, TrapOff(p), w);
    fflush(stderr);
    exit(3);
}
// 真机 32 B 粒度：把 [w, round_up8(w)) 覆盖成"最危险"的 0.0f（位全 0）
static inline void TrapJunkTail(void *base, unsigned long long elemBytes, unsigned long long w) {
    if (!TRAP_JUNK) { return; }
    const unsigned long long ru = (w + 7ull) & ~7ull;
    unsigned char *p = (unsigned char *)base + (unsigned long long)(w * elemBytes);
    for (unsigned long long j = w; j < ru; ++j) {
        for (unsigned long long t = 0; t < elemBytes; ++t) { p[t] = (unsigned char)0; }
        p += elemBytes;
    }
}
template <typename T>
static inline void TrapGatherMask(LocalTensor<T> dst, const LocalTensor<T> &src,
                                  const LocalTensor<uint32_t> &mask, bool srcMode,
                                  uint32_t calCount, GatherMaskParams prm, uint64_t &selectCnt) {
    if (TRAP_ALIGN && (TrapOff(dst.p) & 31ull) != 0ull) { TrapFail("ALIGN_GMask", dst.p, 0ull); }
    GatherMask(dst, src, mask, srcMode, calCount, prm, selectCnt);
    const unsigned long long w = (unsigned long long)selectCnt;
    const unsigned long long ru = (w + 7ull) & ~7ull;
    if (TrapOff(dst.p) + ru * sizeof(T) > 192ull * 1024ull) { TrapFail("BOUND_GMask", dst.p, w); }
    TrapJunkTail((void *)dst.p, (unsigned long long)sizeof(T), w);
}
template <typename T>
static inline void TrapGather(LocalTensor<T> dst, const LocalTensor<T> &src,
                              const LocalTensor<uint32_t> &srcOffset, uint32_t srcBaseAddr,
                              uint32_t count) {
    if (TRAP_ALIGN && (TrapOff(dst.p) & 31ull) != 0ull) { TrapFail("ALIGN_Gath", dst.p, 0ull); }
    for (uint32_t i = 0; i < count; ++i) {
        const uint32_t e = (srcBaseAddr + srcOffset.p[i]) / (uint32_t)sizeof(T);
        if (e >= src.len) { TrapFail("BOUND_Gath", src.p + e, (unsigned long long)i); }
    }
    Gather(dst, src, srcOffset, srcBaseAddr, count);
    const unsigned long long ru = (((unsigned long long)count + 7ull) & ~7ull);
    if (TrapOff(dst.p) + ru * sizeof(T) > 192ull * 1024ull) { TrapFail("BOUND_Gath", dst.p, (unsigned long long)count); }
    TrapJunkTail((void *)dst.p, (unsigned long long)sizeof(T), (unsigned long long)count);
}
#define GatherMask(...) TrapGatherMask(__VA_ARGS__)
#define Gather(...)     TrapGather(__VA_ARGS__)
// =================== 陷阱层结束 ===================
'''


def log(s=''):
    print(s)
    LOG.append(s)


def compose(tag, pkgdir, off, align, junk):
    with io.open(SHIM, 'r', encoding='utf-8') as f:
        shim = f.read()
    with io.open(DRV, 'r', encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = SIM.extract_core(os.path.join(pkgdir, 'op_kernel', 'radius.cpp'))
    fl = ['#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif']
    if off:
        fl.append('#define V1830_BIN_OFF 1')
    trap = TRAP % {'align': 1 if align else 0, 'junk': 1 if junk else 0, 'tag': tag}
    parts = [
        '// 自动生成，勿手改（build/v1840_align.py）  %s' % tag,
        SIM.PRELUDE, SIM.HELPER, SIM.HALF_REF,
        '\n'.join(fl), shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        trap,
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    p = subprocess.run([GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % tag)
    return exe


CASES = (
    # name              n     m     k   r    half ign   seed   kind
    ('a-n1025-k16', 1025, 300, 16, 3.5, 400, False, 18401, 'arm'),
    ('a-n2049-k16', 2049, 300, 16, 3.5, 400, False, 18402, 'arm'),
    ('a-n4097-k16', 4097, 300, 16, 3.5, 400, False, 18403, 'arm'),
    ('a-n5000-k16', 5000, 300, 16, 6.0, 40, False, 18404, 'arm'),
    ('a-n6144-k16', 6144, 300, 16, 3.5, 400, False, 18405, 'arm'),
    ('a-n6656-dec', 6656, 300, 16, 3.5, 400, False, 18406, 'decl'),
)


def run(exe, case, fo, bn=1):
    r, e = AB.run(exe, case, fo, bn=bn)
    return r, (e or '')


def main():
    os.makedirs(OUTD, exist_ok=True)
    log('=' * 116)
    log('[v1840-c6bin3] 对齐/脏尾陷阱层（32 B 写粒度 + 基址对齐）: 判据 P1 旧包必崩 / P2 旧包必错 / P3 新包必过')
    log('=' * 116)

    e_new_clean = compose('new_a1j0', NEW, False, True, False)     # 新包：只开对齐断言
    e_new_full = compose('new_a1j1', NEW, False, True, True)       # 新包：对齐 + 脏尾
    e_old_align = compose('old_a1j0', OLD, False, True, False)     # 旧包：只开对齐断言
    e_old_j0 = compose('old_a0j0', OLD, False, False, False)       # 旧包：全关
    e_old_j1 = compose('old_a0j1', OLD, False, False, True)        # 旧包：只开脏尾
    e_base = compose('base', BASE, False, False, False)            # 父包：全关

    bad = 0
    # ---------- P1：旧包在对齐断言下必须崩在落位 `GatherMask` 上 ----------
    log('')
    log('--- P1: v1830-c6bin2 + 对齐断言（预期 TRAP ALIGN_GMask / exit 3）---')
    for (name, n, m, k, r, half, ign, seed, kind) in CASES[:5]:
        _nm, case = AB.case_of(name, n, m, 2, k, r, ign=ign, seed=seed, half=half)
        r, e = run(e_old_align, case, os.path.join(OUTD, '_p1_%s.txt' % name))
        hit = 'TRAP' in e
        first = ''
        for t in e.split('\n'):
            if t.startswith('TRAP '):
                first = t
                break
        ok = hit
        if not ok:
            bad += 1
        log('  %-14s n=%-5d expect=崩溃  got=%-8s %s' % (name, n, 'TRAP' if hit else '没崩!!', first))
    log('  （`GatherMask(sel, id4, …)` 在数桶趟是 64 B 对齐的，所以**第一条 TRAP 必然落在落位趟** ⇒ 崩点就是判题机 c6 的崩点）')

    # ---------- P2：旧包的缝会被脏尾覆盖 ⇒ 答案错 ----------
    log('')
    log('--- P2: v1830-c6bin2 关对齐断言、开脏尾（预期答案变）---')
    for (name, n, m, k, r, half, ign, seed, kind) in CASES[:5]:
        _nm, case = AB.case_of(name, n, m, 2, k, r, ign=ign, seed=seed, half=half)
        r0, _e0 = run(e_old_j0, case, os.path.join(OUTD, '_p2a_%s.txt' % name))
        r1, _e1 = run(e_old_j1, case, os.path.join(OUTD, '_p2b_%s.txt' % name))
        v = AB.cmp_bytes(r0, r1)
        ok = (v != 'OK')
        if not ok:
            bad += 1
        log('  %-14s n=%-5d vs-无脏尾 = %-8s %s' % (name, n, v, '答错(符合预期)' if ok else '没变!!'))

    # ---------- P3：新包在两条法则下必须与关陷阱逐字节相同 ----------
    log('')
    log('--- P3: v1840-c6bin3 + 对齐断言 + 脏尾（预期全等、无 TRAP、与父包也全等）---')
    for (name, n, m, k, r, half, ign, seed, kind) in CASES:
        _nm, case = AB.case_of(name, n, m, 2, k, r, ign=ign, seed=seed, half=half)
        rc, ec = run(e_new_clean, case, os.path.join(OUTD, '_p3c_%s.txt' % name))
        rf, ef = run(e_new_full, case, os.path.join(OUTD, '_p3f_%s.txt' % name))
        rb, eb = run(e_base, case, os.path.join(OUTD, '_p3b_%s.txt' % name))
        v1 = AB.cmp_bytes(rc, rf)          # 陷阱开/关：必须相同（脏尾被缝刷毒吸收）
        v2 = AB.cmp_bytes(rc, rb)          # 与父包：必须相同（语义不变）
        trap = 'TRAP' in (ef or '')
        ok = (v1 == 'OK') and (v2 == 'OK') and (not trap)
        if not ok:
            bad += 1
        log('  %-14s n=%-5d %-6s 陷阱开/关=%-6s vs-父包=%-6s TRAP=%-5s %s'
            % (name, n, kind, v1, v2, 'YES' if trap else 'no', 'OK' if ok else 'FAIL'))

    # ---------- 判题拓扑 bn=40 上再跑一格 ----------
    log('')
    log('--- bn=40（判题拓扑）同一条判据 ---')
    name, n, m, k, r, half, ign, seed, kind = ('a-n4097-k16-bn40', 4097, 1200, 16, 3.5, 400, False, 18411, 'arm')
    _nm, case = AB.case_of(name, n, m, 2, k, r, ign=ign, seed=seed, half=half)
    rc, ec = run(e_new_clean, case, os.path.join(OUTD, '_p4c.txt'), bn=40)
    rf, ef = run(e_new_full, case, os.path.join(OUTD, '_p4f.txt'), bn=40)
    rb, eb = run(e_base, case, os.path.join(OUTD, '_p4b.txt'), bn=40)
    v1, v2 = AB.cmp_bytes(rc, rf), AB.cmp_bytes(rc, rb)
    ok = (v1 == 'OK') and (v2 == 'OK') and ('TRAP' not in (ef or ''))
    if not ok:
        bad += 1
    log('  %-14s n=%-5d 陷阱开/关=%-6s vs-父包=%-6s %s' % (name, n, v1, v2, 'OK' if ok else 'FAIL'))

    log('')
    if bad == 0:
        log('RESULT: PASS   （P1 旧包必崩 / P2 旧包必错 / P3 新包在 32 B 粒度 + 对齐断言下全等）')
    else:
        log('RESULT: FAIL   （%d 处不符合预登记）' % bad)
    with io.open(os.path.join(OUTD, 'align_trap.log'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(LOG) + '\n')
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
