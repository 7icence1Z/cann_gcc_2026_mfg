# -*- coding: utf-8 -*-
"""v2228 问题 1 定性探针：判题 c6 形状到底进不进 `RadiusGlobalCSR`（kW 臂）？
临时包，跑完即删；正式包一个字节不碰。

host 侧 `USE_CSR=1`（`op_host/radius.cpp` L104-113，kW: D=2/fp32/n<=8192/k∈[9,31]）只是
"把这个臂编进 TU"，**真正进不进由 kernel `RadiusGlobalCSR` 里的一串 return false 决定**。
本地 34 用例里唯一的 kW 形状是 `rej-kw-m512`（m=512）⇒ 撞 L4186 的 `m >= 1024` ⇒
**本地门禁从来没有一条用例真跑过 c6 的 CSR 臂**。本探针补这一格。

计数：`csr` = 调用 `RadiusGlobalCSR<2,false>` 的核数；
      `ok`  = 它返回 true（⇒ 本核当家，UbDirect 不进）；
      `stg` = 过了全部形状/容量闸、走到 DD==2 的容量搜索（L4275）；
      `decl`= 容量搜索失败 `if (!picked) return false;`（L4302）；
      `ub`  = 进 `RadiusUbDirect` 的核数。
"""
import importlib.util
import io
import os
import shutil
import sys
import zlib

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2224-c6-break')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2228-probe-tmp')
LOG = os.path.join(ROOT, 'build', 'v2228_csr', '_probe.log')
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

HEAD = r'''
// ===== [v2228 PROBE] CSR 准入定性计数（仅临时探针包）=====
#include <cstdio>
static long long gPvCsr = 0, gPvOk = 0, gPvStg = 0, gPvDecl = 0, gPvUb = 0;
static long gPvK = -1, gPvN = -1, gPvM = -1;
static void V2228ProbeShape(long k, long n, long m) { if (gPvK < 0) { gPvK = k; gPvN = n; gPvM = m; } }
struct V2228ProbeDump {
    ~V2228ProbeDump() {
        void *fp = (void *)fopen("__LOG__", "a");
        if (!fp) { return; }
        fprintf((FILE *)fp, "k=%ld n=%ld m=%ld | csr=%lld ok=%lld stg=%lld decl=%lld ub=%lld\n",
                gPvK, gPvN, gPvM, gPvCsr, gPvOk, gPvStg, gPvDecl, gPvUb);
        fclose((FILE *)fp);
    }
} gPvD;
'''.replace('__LOG__', LOG.replace('\\', '/'))

INJ = [
    # ① CSR 调用点（D=2 / fp32）：记调用 + 成败
    ('            if (RadiusGlobalCSR<2, false>(args_, DevSyncAll{})) { return; }',
     '            { V2228ProbeShape((long)kk, (long)n, (long)m);\n'
     '              const bool okv = RadiusGlobalCSR<2, false>(args_, DevSyncAll{});\n'
     '              __atomic_fetch_add(&gPvCsr, 1, __ATOMIC_RELAXED);\n'
     '              if (okv) { __atomic_fetch_add(&gPvOk, 1, __ATOMIC_RELAXED); return; } }'),
    # ② 过闸：DD==2 容量搜索入口
    ('            bool picked = false;\n            for (int32_t ci = ci0; ci < 5 && !picked; ++ci) {',
     '            __atomic_fetch_add(&gPvStg, 1, __ATOMIC_RELAXED);\n'
     '            bool picked = false;\n            for (int32_t ci = ci0; ci < 5 && !picked; ++ci) {'),
    # ③ 容量搜索失败（DD==2）
    ('            if (!picked) { return false; }                        // 判据与核号无关 ⇒ 40 核一致回退',
     '            if (!picked) { __atomic_fetch_add(&gPvDecl, 1, __ATOMIC_RELAXED); return false; }'),
    # ④ 进 RadiusUbDirect（c6 的"暴力扫"臂）
    ('    for (int32_t j = 0; j < 8; ++j) { ixi.SetValue((uint32_t)j, j); }',
     '    __atomic_fetch_add(&gPvUb, 1, __ATOMIC_RELAXED);\n'
     '    for (int32_t j = 0; j < 8; ++j) { ixi.SetValue((uint32_t)j, j); }'),
]

# 判题 c6 候选形状：D=2 / fp32 / n∈[4096,8192] / m=4320 / k∈[9,31]
CASES = [
    ('k12-n6000-m4320', 6000, 4320, 2, 12, 6.0, 40),
    ('k09-n6000-m4320', 6000, 4320, 2,  9, 6.0, 40),
    ('k31-n8192-m4320', 8192, 4320, 2, 31, 6.0, 40),
    ('k16-n6000-m4320', 6000, 4320, 2, 16, 6.0, 40),   # k%8==0 ⇒ !kW ⇒ 应走别的臂
]


def main():
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    kp = os.path.join(DST, 'op_kernel', 'radius.cpp')
    t = io.open(kp, encoding='utf-8', newline='').read()
    anchor = 'struct RadiusCoreArgs {'
    assert t.count(anchor) == 1
    t = t.replace(anchor, HEAD + '\n' + anchor)
    for old, new in INJ:
        assert t.count(old) == 1, '锚点命中 %d 次: %r' % (t.count(old), old[:70])
        t = t.replace(old, new)
    io.open(kp, 'w', encoding='utf-8', newline='\n').write(t)
    print('探针包: %s' % DST)

    spec = importlib.util.spec_from_file_location(
        'rs', os.path.join(ROOT, 'build', 'v2202_suite', 'run_suite.py'))
    rs = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rs)
    exe, cdt = rs.build_exe('v2228-probe-tmp', '_probe')
    print('编译: OK  %.2f s  (%s)' % (cdt, os.path.basename(exe)))

    if os.path.exists(LOG):
        os.remove(LOG)
    rows = []
    for name, n, m, d, k, r, bn in CASES:
        c = rs.ab.case_of(name, n, m, d, k, r, ign=False, dtype='f32',
                          seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 11,
                          nohit=False, same=False, bx=1, by=1, half=400)[1]
        out = os.path.join(rs.OUTD, 'v2228-probe_%s.txt' % name)
        raw, err = rs.ab.run(exe, c, out, bn)
        if raw is None:
            print('%-20s b%-2d CRASH %s' % (name, bn, (err or '')[-160:]))
            rows.append((name, 'CRASH', None))
            continue
        ok, msg, _det = rs.cmp_gold(raw, c)
        print('%-20s b%-2d %s  %s' % (name, bn, 'PASS' if ok else 'FAIL', (msg or '')[:70]))
        rows.append((name, 'PASS' if ok else 'FAIL', None))

    print('-' * 100)
    print('%-20s %4s %5s %6s | %4s %4s %4s %5s %4s | %s' %
          ('case', 'k', 'n', 'm', 'csr', 'ok', 'stg', 'decl', 'ub', '结论'))
    txt = io.open(LOG, encoding='utf-8', errors='replace').read().strip().split('\n')
    lines = [l for l in txt if l.strip()]
    assert len(lines) == len(CASES), '日志行数 %d != 用例 %d' % (len(lines), len(CASES))
    for i, ln in enumerate(lines):
        f = dict(kv.split('=', 1) for kv in ln.replace('|', ' ').split() if '=' in kv)
        csr, ok, ub = int(f['csr']), int(f['ok']), int(f['ub'])
        verdict = ('CSR 当家' if ok >= 40 and ub == 0 else
                   ('CSR 试过但全退 ⇒ UbDirect' if csr >= 40 and ok == 0 and ub >= 40 else
                    ('混合：%d 核 CSR / %d 核 Ub' % (ok, ub) if ok or ub else '都没进？')))
        print('%-20s %4s %5s %6s | %4d %4d %4d %5s %4d | %s' %
              (CASES[i][0], f['k'], f['n'], f['m'], csr, ok, int(f['stg']), f['decl'], ub, verdict))
    shutil.rmtree(DST)
    print('临时探针包已删除: 存在=%s' % os.path.isdir(DST))
    print('RESULT: %s' % ('PASS' if all(r[1] == 'PASS' for r in rows) else 'FAIL'))


if __name__ == '__main__':
    main()
