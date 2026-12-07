# -*- coding: utf-8 -*-
"""v2395-vechist 生成器：从冻结父包 v2335-us4-fma 复制，只改 op_kernel/radius.cpp。

唯一变量：阶段 2 的 `cidP` 缓存（`cidP[dst+t] = u.cidA[t]`）由 790 次逐点标量 SetValue
改成 2 条 int32 `Adds(dst, src, 0)`（8 lane 对齐段）+ <8 lane 标量尾巴。
`cAcc[cid]++` 的标量读-改-写**不动**（价目见 NOTES.md §3，向量化结构上更贵）。

用法： python -X utf8 -B build/v2395_build.py [build|check]
"""
import hashlib
import io
import os
import shutil
import subprocess
import sys

ROOT = r'D:\cann_gcc_2026_mfg'
BASE = os.path.join(ROOT, 'ops', 'radius', 'v2335-us4-fma')
PKG = os.path.join(ROOT, 'ops', 'radius', 'v2395-vechist')
KREL = os.path.join('op_kernel', 'radius.cpp')
KEEP = [
    os.path.join('op_kernel', 'radius.cpp'),
    os.path.join('op_kernel', 'radius_tiling.h'),
    os.path.join('op_kernel', 'tiling_key_radius.h'),
    os.path.join('op_host', 'radius.cpp'),
]

OLD_P = '''        const int32_t pb0 = (int32_t)(st - p0);
        for (int32_t t = 0; t < len; ++t) {
            const int32_t cid = u.cidA.GetValue((uint32_t)t);
            u.cAcc.SetValue((uint32_t)cid, u.cAcc.GetValue((uint32_t)cid) + 1.0f);
            if (cidCache) { cidP.SetValue((uint32_t)(cidBase + pb0 + t), cid); }
        }'''

NEW_P = '''        const int32_t pb0 = (int32_t)(st - p0);
        // ===== [v2395] 点侧：`cidP` 缓存是 `u.cidA` 的**连续拷贝**，不需要逐点标量存 =====
        //   唯一变量（NOTES.md §2）：`cidP[cidBase+pb0+t] = cid` 由 `len` 次标量 SetValue
        //   改成「1 条 int32 `Adds(dst, u.cidA, 0)` 搬 `len&~7` lane + 余数标量」。
        //   · 逐位相同：整数 `x + 0` 无舍入；源 `u.cidA[0,len)` 与旧的 `cid` 逐 lane 同值。
        //   · 边界：向量写恒为 8 lane 的倍数（`len&~7`）⇒ 绝不越过 `[cidBase+npt+nq)`；
        //     `u.dd`（= cidP 宿主）只到 `oTM`，多写 1 个 32 B 块就会污染 `u.tmp`（UB 布局见
        //     RadiusCsrUB L3626-3631），所以**不能**直接写 `len`（硬件按 32 B 取整）。
        //   · 余数 <8 lane 走标量，与父包同址同值。
        if (cidCache) {
            const int32_t len8 = len & ~7;
            if (len8 > 0) {
                Adds(cidP[(uint32_t)(cidBase + pb0)], u.cidA, (int32_t)0, (uint32_t)len8);
                PipeBarrier<PIPE_V>();
            }
            for (int32_t t = len8; t < len; ++t) {
                cidP.SetValue((uint32_t)(cidBase + pb0 + t), u.cidA.GetValue((uint32_t)t));
            }
        }
        // `cAcc[cid]++` 保持不变：价目见 NOTES.md §3（V=790 < B=1024 ⇒ 任何向量化都更贵）。
        for (int32_t t = 0; t < len; ++t) {
            const int32_t cid = u.cidA.GetValue((uint32_t)t);
            u.cAcc.SetValue((uint32_t)cid, u.cAcc.GetValue((uint32_t)cid) + 1.0f);
        }'''

OLD_Q = '''        const int32_t qb0 = (int32_t)(st - q0);
        for (int32_t t = 0; t < len; ++t) {
            const int32_t cid = u.cidA.GetValue((uint32_t)t);
            u.qAcc.SetValue((uint32_t)cid, u.qAcc.GetValue((uint32_t)cid) + 1.0f);
            if (cidCache) { cidP.SetValue((uint32_t)(cidBase + (int32_t)npt + qb0 + t), cid); }
        }'''

NEW_Q = '''        const int32_t qb0 = (int32_t)(st - q0);
        // ===== [v2395] 查询侧：同点侧，同一个变量（dst 基址 = cidBase+npt+qb0）=====
        if (cidCache) {
            const int32_t len8 = len & ~7;
            if (len8 > 0) {
                Adds(cidP[(uint32_t)(cidBase + (int32_t)npt + qb0)], u.cidA, (int32_t)0, (uint32_t)len8);
                PipeBarrier<PIPE_V>();
            }
            for (int32_t t = len8; t < len; ++t) {
                cidP.SetValue((uint32_t)(cidBase + (int32_t)npt + qb0 + t), u.cidA.GetValue((uint32_t)t));
            }
        }
        for (int32_t t = 0; t < len; ++t) {
            const int32_t cid = u.cidA.GetValue((uint32_t)t);
            u.qAcc.SetValue((uint32_t)cid, u.qAcc.GetValue((uint32_t)cid) + 1.0f);
        }'''

EDITS = [('P', OLD_P, NEW_P), ('Q', OLD_Q, NEW_Q)]


def md5(b):
    return hashlib.md5(b).hexdigest()


def build():
    if os.path.isdir(PKG):
        shutil.rmtree(PKG)
    for rel in KEEP:
        d = os.path.join(PKG, os.path.dirname(rel))
        os.makedirs(d, exist_ok=True)
        shutil.copyfile(os.path.join(BASE, rel), os.path.join(PKG, rel))
    src = io.open(os.path.join(BASE, KREL), encoding='utf-8', newline='').read()
    assert src.count('\r') == 0, 'baseline must be raw LF'
    for key, old, new in EDITS:
        n = src.count(old)
        assert n == 1, 'hunk %s hits %d times' % (key, n)
        src = src.replace(old, new)
    out = os.path.join(PKG, KREL)
    io.open(out, 'w', encoding='utf-8', newline='').write(src)
    b = io.open(out, 'rb').read()
    assert b.count(b'\r\n') == 0 and b[:3] != b'\xef\xbb\xbf' and b'\xef\xbf\xbd' not in b
    print('built %s' % out)
    return b


def report():
    tot = 0
    for rel in KEEP:
        b = io.open(os.path.join(PKG, rel), 'rb').read()
        tot += len(b)
        bb = io.open(os.path.join(BASE, rel), 'rb').read()
        print('  %-30s %7d B  %s  %s' % (rel.replace(os.sep, '/'), len(b), md5(b),
                                         '=base' if b == bb else 'CHANGED'))
    print('  4 文件合计 %d B (<%d)' % (tot, 390 * 1024))
    s = io.open(os.path.join(PKG, KREL), encoding='utf-8', newline='').read()
    print('  kernel 行数 %d（父包 %d）CRLF=0 BOM=0 FFFD=0'
          % (s.count('\n'), io.open(os.path.join(BASE, KREL), encoding='utf-8', newline='').read().count('\n')))


if __name__ == '__main__':
    act = sys.argv[1] if len(sys.argv) > 1 else 'build'
    if act == 'build':
        build()
        report()
    elif act == 'check':
        r = subprocess.run([sys.executable, '-X', 'utf8', '-B',
                            os.path.join(ROOT, 'build', 'laneprobe.py'), 'v2395-vechist'],
                           cwd=ROOT, capture_output=True, text=True, encoding='utf-8', errors='replace')
        for ln in (r.stdout or '').split('\n'):
            if ln.startswith('c4-') or ln.startswith('c6-') or '[LOCAL COUNT]' in ln:
                print(ln)
