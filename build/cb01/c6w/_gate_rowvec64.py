# -*- coding: utf-8 -*-
"""_gate_rowvec64.py v2 —— 只在【临时副本】上补一个薄垫片（前置声明），做 父包 vs 子包 逐字节对拍。
⛔ 不改 build/research/2dtile/** 任何文件；产物全部落在 build/cb01/c6w/_tmp64/。
⚠️ 这里的绿【不是】原门禁的绿：原门禁 `_suite_vec` / `_suite_pc` 的 B TU 对 v1607 **仍红**
   （它们的 shim 把 `Cast(int64<-int32)` 定义在**内联 kernel 之后** ⇒ declaration-after-use）。
   平台侧依据仍是 `v809` 判题 8/8 Pass（AGENTS §0.8.1）。
"""
import filecmp, glob, io, os, re, shutil, subprocess, sys

C6 = r"D:\cann_gcc_2026_mfg\build\cb01\c6w"
PC = r"D:\cann_gcc_2026_mfg\build\research\2dtile\_suite_pc"
TMP = os.path.join(C6, '_tmp64')
os.makedirs(TMP, exist_ok=True)

DECL = '''namespace AscendC {
// 薄垫片：只补【前置声明】。实现沿用 TU 自带那一份（原 L1986，逐元素 SetValue 语义），
// 不重复实现（否则 redefinition）；这里只负责让 kernel 的调用点能看见它。
inline void Cast(LocalTensor<int64_t> dst, const LocalTensor<int32_t> &src, RoundMode rm, int32_t count);
}'''


def build(pkg):
    src = os.path.join(PC, '_tu_%s_B.cpp' % pkg)
    if not os.path.exists(src):
        return None, '缺 TU %s' % src
    t = io.open(src, encoding='utf-8', newline='').read()
    assert '\r' not in t
    lines = t.split('\n')
    anchor = None
    for i, l in enumerate(lines):
        if l.strip() == '}  // namespace AscendC':
            anchor = i + 1
            break
    if anchor is None:
        return None, '找不到 shim 收尾'
    lines.insert(anchor, DECL)
    tgt = os.path.join(TMP, 'tu_%s_B64.cpp' % pkg)
    io.open(tgt, 'w', encoding='utf-8', newline='\n').write('\n'.join(lines))
    exe = os.path.join(TMP, '%s_B64.exe' % pkg)
    gxx = shutil.which('g++') or shutil.which('c++')
    p = subprocess.run([gxx, '-O2', '-std=c++17', '-w', '-o', exe, tgt],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        errs = [l for l in (p.stderr or '').split('\n') if 'error' in l]
        return None, '编译失败(%d): %s' % (len(errs), errs[0][:150] if errs else '?')
    return exe, 'OK'


P, C = 'v1604-wslot2', 'v1607-rowvec'
exeP, sP = build(P)
exeC, sC = build(C)
print("parent :", sP, "| child :", sC)
if exeP is None or exeC is None:
    print("RESULT: 停（%s / %s）" % (sP, sC))
    sys.exit(1)

cases = sorted(glob.glob(os.path.join(PC, '*.txt')))
cases = [c for c in cases if not os.path.basename(c).startswith('_out')]
print("用例数:", len(cases))
bad = 0
for c in cases:
    nm = os.path.basename(c)[:-4]
    oP = os.path.join(TMP, '_oP_%s.txt' % nm)
    oC = os.path.join(TMP, '_oC_%s.txt' % nm)
    for exe, out in ((exeP, oP), (exeC, oC)):
        subprocess.run([exe, c, out, '0', '40'], capture_output=True)
    ok = os.path.exists(oP) and os.path.exists(oC) and filecmp.cmp(oP, oC, shallow=False)
    if not ok:
        bad += 1
        print("  ✗ %-28s 父≠子" % nm)
print("=== %d/%d 逐字节一致 ===" % (len(cases) - bad, len(cases)))
print("RESULT: %s" % ('PASS（临时副本上；非原门禁；bn=40）' if bad == 0 and cases else 'FAIL'))
