# -*- coding: utf-8 -*-
"""本地预演：把 v2157 复制到 build/c6_kw_fix/pkg，打上 P0 补丁，再派生一个 40 线程门禁副本。

产物（全部在 build/c6_kw_fix/ 下，不碰 ops/radius 与既有 build/*.py）：
    pkg/                打完补丁的包副本（4 文件）
    v2166_verify.py     由 build/v2157_verify.py 派生：路径重定向 + 3 处口径更新
    out/                编译中间物与 bin

用法： python -X utf8 -B build\\c6_kw_fix\\make_poc.py [--rebench]
"""
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2157-c6-csr-optc')
PKGDIR = os.path.join(HERE, 'pkg')
BENCH_SRC = os.path.join(ROOT, 'build', 'v2157_verify.py')
BENCH_DST = os.path.join(HERE, 'v2166_verify.py')

BENCH_EDITS = [
    ('路径重定向', 1,
     "ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))\n"
     "PKG = os.environ.get('PKG', 'v2157-c6-csr-optc')\n"
     "KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')\n"
     "HOST = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_host', 'radius.cpp')\n"
     "TILH = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius_tiling.h')\n"
     "TKEY = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'tiling_key_radius.h')\n"
     "OUTD = os.path.join(ROOT, 'build', 'v2157_verify_out')\n",
     "ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))\n"
     "PKG = os.environ.get('PKG', 'v2166-c6-csr-kw')\n"
     "PKGDIR = os.path.abspath(os.environ.get('PKGROOT') or os.path.join(ROOT, 'ops', 'radius', PKG))\n"
     "KERNEL = os.path.join(PKGDIR, 'op_kernel', 'radius.cpp')\n"
     "HOST = os.path.join(PKGDIR, 'op_host', 'radius.cpp')\n"
     "TILH = os.path.join(PKGDIR, 'op_kernel', 'radius_tiling.h')\n"
     "TKEY = os.path.join(PKGDIR, 'op_kernel', 'tiling_key_radius.h')\n"
     "OUTD = os.path.join(ROOT, 'build', 'c6_kw_fix', 'out')\n"),

    ('STATIC qsMin + id 口径断言', 1,
     "    if 'const int32_t qsMin = (kW && o1A) ? 0 : (int32_t)nqA;' not in KSRC:\n"
     "        fails.append('qsMin is not o1A-aware')\n",
     "    if 'const int32_t qsMin = (int32_t)nqA;' not in KSRC:\n"
     "        fails.append('qsMin is not pinned to nqA (kW must keep the query planes in o0)')\n"
     "    _nid = len(re.findall(r'pCN\\[\\(uint32_t\\)qi\\]', KSRC))\n"
     "    print('   —— `pCN[(uint32_t)qi]`（查询 id 口径） = %d 处（必须 5）' % _nid)\n"
     "    if _nid != 5:\n"
     "        fails.append('pCN id-indexed sites %d != 5' % _nid)\n"
     "    if 'kW ? (int64_t)(qbase' in KSRC:\n"
     "        fails.append('pCN still position-indexed under kW')\n"
     "    _no0 = len(re.findall(r'RadiusRow64Out\\(gO0, a\\.o0, ', KSRC))\n"
     "    print('   —— `RadiusRow64Out(gO0, a.o0, ...)`（o0 逐行按 id） = %d 处（必须 1）' % _no0)\n"
     "    if _no0 != 1:\n"
     "        fails.append('o0 per-row id write sites %d != 1' % _no0)\n"),

    ('EXEC 删掉 kW 回退豁免', 1,
     "        if kw and not legacy_kw:\n"
     "            exp = 0                                # KEYFIX8 后的合法期望：回退标量链\n",
     "        #   [v2166] `kAny` 不再限制 `(k & 7) == 0` ⇒ `kW` 的合法期望就是"
     "「模型说进臂就 40 核全进」。\n"
     "        #   `legacy_kw` 只留作报告标签（v2157 曾把它当\"允许失败\"，本包删掉那条豁免）。\n"),

    ('EXEC 容量回退按读数识别', 1,
     "        dense = ((not good) and (name == 'd-n2048-k8-r20') and ok == 0\n"
     "                 and unw == (0, 0) and viol == 0 and aln == 0 and nqs == m)\n",
     "        #   [v2166] 「模型说进臂、内核容量不装 ⇒ 40 核一致回退」是**合法**结论（逐字节 A==B）：\n"
     "        #   v2157 用 `if kw and not legacy_kw: exp = 0` 把 kW 整族都当成这种情况，"
     "所以模型对容量的\n"
     "        #   乐观（模型允许查询面溢进 o1，v2166 禁止）从来没暴露。改成按读数识别并单列。\n"
     "        dense = ((not good) and (ok == 0) and eq\n"
     "                 and unw == (0, 0) and viol == 0 and aln == 0 and nqs == m)\n"),

    ('NEGCTL 期望改为「任何进臂的 kW 都必亮」', 1,
     "        _lkw = bool(L) and (9 <= k <= 31) and (4096 <= n <= 8192) and ((k & 7) != 0)\n"
     "        expect_fire = (L is not None) and bool((L or {}).get('kW')) and \\\n"
     "                      (not (((k & 7) != 0) and not _lkw))\n",
     "        #   [v2166] 进臂的 `kW` 形状现在**两个面**都走 `RadiusRow64Out`（相位 0 时发 DMA）\n"
     "        #   ⇒ 负对照必须点亮。这条同时是「新分支真的执行了」的插桩证据。\n"
     "        #   ⚠️ 例外：`kk*8 < 32`（即 `k <= 3`）时 `hd = ((n*8)&~31)>>3 == 0` ⇒ 助手不发 DMA、\n"
     "        #   全走标量存 ⇒ 结构上不可能点亮探针 24（这类形状本来也不存在 32 B 风险）。\n"
     "        expect_fire = (L is not None) and bool((L or {}).get('kW')) and (k * 8 >= 32)\n"),

    ('标签 DENSE-DECLINE -> MODEL-OPTIMISTIC', 1,
     "print('   DENSE-DECLINE = ", "print('   MODEL-OPTIMISTIC (容量回退，逐字节仍 A==B) = "),
]

BENCH_COSMETIC = [
    ('=== [v2157]', '=== [v2166]'),
    ('[v2157-c6-csr-optc] verification bench', '[v2166-c6-csr-kw] verification bench (POC fork of v2157)'),
]


def main():
    rebench = '--rebench' in sys.argv
    if not os.path.isdir(PKGDIR) or rebench:
        if os.path.isdir(PKGDIR):
            shutil.rmtree(PKGDIR)
        shutil.copytree(SRC, PKGDIR)
        print('copied %s -> %s' % (SRC, PKGDIR))
    # 1) 打补丁（子进程，走 patch_kw.py 的守卫与自检）
    env = dict(os.environ, PKG='v2166-c6-csr-kw', PKGROOT=PKGDIR)
    applied = os.path.join(HERE, 'applied_v2166-c6-csr-kw.txt')
    if os.path.exists(applied):
        os.remove(applied)
    r = subprocess.run([sys.executable, '-X', 'utf8', '-B', os.path.join(HERE, 'patch_kw.py')],
                       env=env, capture_output=True, text=True, encoding='utf-8', errors='replace')
    print(r.stdout or '', end='')
    if r.returncode != 0:
        sys.stderr.write(r.stderr or '')
        print('RESULT: PATCH FAILED'); return 1

    # 2) 派生门禁
    txt = open(BENCH_SRC, encoding='utf-8', newline='').read()
    for name, cnt, old, new in BENCH_EDITS:
        got = txt.count(old)
        if got != cnt:
            print('BENCH ANCHOR FAIL: %s want=%d got=%d' % (name, cnt, got)); return 1
        txt = txt.replace(old, new)
        print('  [bench OK] %s' % name)
    for old, new in BENCH_COSMETIC:
        txt = txt.replace(old, new)
    with open(BENCH_DST, 'w', encoding='utf-8', newline='\n') as f:
        f.write(txt)
    print('wrote %s (%d B)' % (BENCH_DST, len(txt.encode('utf-8'))))
    print('RESULT: POC READY')
    return 0


if __name__ == '__main__':
    sys.exit(main())
