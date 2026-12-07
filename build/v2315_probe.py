# -*- coding: utf-8 -*-
"""v2315/v2317 的 bn=40 探针（含**超密**用例：hits > 2*K）。

目的：
  ① 证明 `v2315` 的 `GatherMask -> cS[rowOff]` 在 `popcount > kk8` 时冲出本行：
     桩 `shim2dt.h` L384-400 的压实是 `for i<calCount: if bit: dst[w++] = src[i]`，**对 dst 无边界检查**，
     所以 `w` 最大到 `popcount`，而行宽只有 `kk8` ⇒ 越界 / 冲毁下一行 `-1`。
  ② 对**回退版**（`v2317`，保留 `tmpf`+`Adds`）验证：0 越界、0 diff。
  ③ 顺带量 `selv`（压实计数）与 `rowOff+selv` 的越界量。

用法：python -B build\\v2315_probe.py <包名>
"""
import importlib.util
import io
import os
import re
import subprocess
import sys
import zlib

ROOT = r'D:\cann_gcc_2026_mfg'
os.chdir(ROOT)
spec = importlib.util.spec_from_file_location('rs', os.path.join(ROOT, 'build', 'v2202_suite', 'run_suite.py'))
rs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rs)
ab = rs.ab
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2315-us4-fast'
OUT = os.path.join(ROOT, 'build', 'v2315_probe_out', PKG)
os.makedirs(OUT, exist_ok=True)

ANCH = 'GatherMask(cS[rowOff].template ReinterpretCast<int32_t>(),'
PRINT = (' fprintf(stderr, "@@P q=%d t=%d nq=%d q0=%d kk8=%d rowOff=%d al=%d nvu=%d\\n",'
         ' (int)(qs0 + q0 + (int64_t)t), (int)t, (int)nq, (int)q0, (int)kk8, (int)rowOff,'
         ' (int)al, (int)nvu); fflush(stderr);\n            ')
# ★ 压实之后的实际写出量：整段调用按正则整体匹配（三行、空白弹性），确保唯一
RE_CALL = re.compile(
    r'(GatherMask\(cS\[rowOff\]\.template ReinterpretCast<int32_t>\(\),\s*'
    r'ixf\.template ReinterpretCast<int32_t>\(\),\s*'
    r'mk8U\[mOff\], true, nvu, \{1, 1, 0, 0\}, selv\);)')
PRINT2 = (' fprintf(stderr, "@@S q=%d kk8=%d rowOff=%d selv=%d end=%d spill=%d over=%d\\n",'
          ' (int)(qs0 + q0 + (int64_t)t), (int)kk8, (int)rowOff, (int)selv,'
          ' (int)rowOff + (int)selv, (int)rowOff + (int)selv - ((int)rowOff + (int)kk8),'
          ' ((int)rowOff + (int)selv > 1024) ? 1 : 0); fflush(stderr);')
RE_P = re.compile(r'@@P q=(-?\d+) t=(-?\d+) nq=(-?\d+) q0=(-?\d+) kk8=(-?\d+) rowOff=(-?\d+) al=(-?\d+) nvu=(-?\d+)')
RE_S = re.compile(r'@@S q=(-?\d+) kk8=(-?\d+) rowOff=(-?\d+) selv=(-?\d+) end=(-?\d+) spill=(-?\d+) over=(-?\d+)')


def pick_cases():
    tab = rs.CASES
    out = []
    for e in tab:
        s = repr(e)
        for tag in ('c1-', 'c2-', 'c7-', 'c8-'):
            if "'" + tag in s:
                out.append(e)
                break
    # n<=2048 自造格（门禁自带 c1/c2/c8 是 n=8192/4097 > 2048 ⇒ 进不去 SmallDirect）
    out += [
        ('v-c1-sparse', 1024, 75, 3, 8, 6.0, 'f32', 0, False, 400, 1, 1, (40,)),
        ('v-c7-sparse', 1024, 75, 3, 8, 6.0, 'f16', 0, False, 400, 1, 1, (40,)),
        ('v-c8-sparse', 1024, 45, 2, 8, 6.0, 'f16', 0, False, 400, 1, 2, (40,)),
        # ★★ 超密：half=4 ⇒ 1024 点全挤在 [-2,2]，r=6.0 ⇒ 每条查询命中≈全部点 ⇒ popcount >> kk8=8
        ('v-c1-DENSE', 1024, 75, 3, 8, 6.0, 'f32', 0, False, 4, 1, 1, (40,)),
        ('v-c7-DENSE', 1024, 75, 3, 8, 6.0, 'f16', 0, False, 4, 1, 1, (40,)),
        ('v-c8-DENSE', 1024, 45, 2, 8, 6.0, 'f16', 0, False, 4, 1, 2, (40,)),
        ('v-c1-DENSE-r20', 1024, 75, 3, 8, 20.0, 'f32', 0, False, 8, 1, 1, (40,)),
    ]
    return out


def build_exe():
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in rs.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX %s' % old[:40]
        drv = drv.replace(old, new)
    for old, new in (('RadiusRunRange<DD, FP16>(', 'RadiusRunRange<DD, FP16, true, false>('),):
        assert drv.count(old) >= 1
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp'))
    n_call = len(RE_CALL.findall(core))
    print('包=%s  GatherMask->cS 锚点=%d  整段调用=%d' % (PKG, core.count(ANCH), n_call))
    if core.count(ANCH):
        assert core.count(ANCH) == 1
        core = core.replace(ANCH, PRINT + ANCH)
    if n_call:
        assert n_call == 1, '整段调用不唯一 %d' % n_call
        core = RE_CALL.sub(lambda mm: mm.group(1) + PRINT2, core, count=1)
    for old, new in rs.INJ:
        assert core.count(old) == 1, 'INJ %s' % old[:50]
        core = core.replace(old, new)
    parts = ['// autogen build/v2315_probe.py pkg=%s' % PKG,
             '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
             rs.DECL, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
             '#define V2202_SHIM_INLINED 1', rs.SHIMBASE, rs.SHIMTXT,
             'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1', core,
             rs.RUNTIME, drv + rs.DUMP]
    tu = os.path.join(OUT, '_tu.cpp')
    exe = os.path.join(OUT, '_probe.exe')
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        errs = [l for l in ((p.stdout or '') + (p.stderr or '')).split('\n') if 'error:' in l]
        sys.stderr.write('\n'.join(errs[:12]) + '\n')
        raise SystemExit('编译失败')
    return exe


def main():
    exe = build_exe()
    print('编译: OK   （强制 SMALL_US=true，bn=40）')
    bad = 0
    for e in pick_cases():
        name, n, m, d, k, r, dt, ign, same, hf, bx, by, bns = e[:13]
        case = ab.case_of(name, n, m, d, k, r, ign=bool(ign), dtype=dt,
                          seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                          nohit=False, same=same, bx=bx, by=by, half=hf)[1]
        out = os.path.join(OUT, 'x_%s.txt' % re.sub(r'\W+', '_', name))
        raw, err = ab.run(exe, case, out, 40)
        ok = rs.cmp_gold(raw, case)[0] if raw is not None else None
        ss = [tuple(int(x) for x in g.groups()) for g in RE_S.finditer(err or '')]
        pp = [tuple(int(x) for x in g.groups()) for g in RE_P.finditer(err or '')]
        if not ss:
            print('%-14s n=%-5d half=%-3d gold=%-4s 未进 SmallDirect（或该包无此改动）' % (
                name, n, hf, 'OK' if ok else ('BAD' if ok is False else '?')))
            if ok is False:
                bad += 1
            continue
        sel = [t[3] for t in ss]
        sp = [t[5] for t in ss]
        ov = sum(t[6] for t in ss)
        kk8 = sorted(set(t[1] for t in ss))
        nvu = sorted(set(t[7] for t in pp)) if pp else []
        nq = len(ss)
        print('%-14s n=%-5d half=%-3d gold=%-4s 压实=%-4d selv: p50=%-4d max=%-4d | kk8=%s nvu=%s | 行内溢出(max)=%-5d 出 cS=%d' % (
            name, n, hf, 'OK' if ok else ('BAD' if ok is False else '?'), nq,
            sorted(sel)[len(sel) // 2], max(sel), kk8, nvu, max(sp), ov))
        if ok is False or ov:
            bad += 1
    print('RESULT: %s' % ('PASS' if bad == 0 else 'FAIL(%d)' % bad))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
