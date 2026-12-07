# -*- coding: utf-8 -*-
#   [v2555-us4noprep 自证驱动] 复刻 `build/v2202_suite/run_suite.py` 的整套对拍，
#   只把模块级 `CASES` 换成 **`RadiusSmallDirect`（n <= 2048 小格直扫臂）形状族**。
#   为什么必需：常设三门的用例 n ∈ {1025, 2049, 4096, 8192, 16385, 24576}，其中
#   `RadiusSmallDirect` 的硬门是 `n >= 64 && n <= 2048` ⇒ 常设用例里**只有 n=1025 一条**
#   进这个臂，而本包唯一变量（造表扇出）只在这个臂里 ⇒ 不另立形状门，机制就是零覆盖
#   （AGENTS.md §9 ⑳：门禁全跑 bn=1，任何每核 / 批数相关的分支都零覆盖）。
#
#   本脚本 **不改** build/ 下任何既有文件，也不改 ops/ 下任何既有包：只 import 后覆盖
#   `CASES`，并（可选的变异自证）**临时**改写本包自己的 kernel 源、跑完在 finally 里逐字节还原。
#
#   用法：
#     python -X utf8 -B build/us4verify/run_us4verify.py v2555-us4noprep
#     python -X utf8 -B build/us4verify/run_us4verify.py v2555-us4noprep --mutant=fan2
#   变异体 `fan2`：把造表内层扇出 `mf <= 3u` 改成 `mf <= 2u` ⇒ 每轮少写 `[3sp, 4sp)` 那一段，
#   下标表出现每 4 段一缺的空洞 ⇒ 落在空洞里的点下标全 0（假命中）⇒ 期望本门 **变红**。
import importlib.util
import os
import sys

ROOT = r'D:\cann_gcc_2026_mfg'
SUITE = os.path.join(ROOT, 'build', 'v2202_suite', 'run_suite.py')

#   变异体：锚点必须**恰好出现 1 次**（防锚点漂移后静默变异失败）
MUTANTS = {
    'fan2': [('for (uint32_t mf = 1u; mf <= 3u; ++mf) {',
              'for (uint32_t mf = 1u; mf <= 2u; ++mf) {')],
    # 变异体 `sh1`：把最后一轮的截断算错（少写 8 格），只影响 `nvu % sp != 0` 的尾部
    'sh1':  [('Adds(ixf[off], ixf, (float)(int32_t)off,    c8);',
              'Adds(ixf[off], ixf, (float)(int32_t)off,    (c8 > 8) ? (c8 - 8) : c8);')],
}


def load_suite():
    spec = importlib.util.spec_from_file_location('v2202_rs_us4v', SUITE)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def apply_mutant(pkg, name):
    """临时改写**本包自己**的 kernel 源，返回 (路径, 原字节) 供 finally 还原。"""
    assert name in MUTANTS, '未知变异体 %s（可选 %s）' % (name, '/'.join(MUTANTS))
    path = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    with open(path, 'rb') as f:
        raw = f.read()
    txt = raw.decode('utf-8')
    for old, new in MUTANTS[name]:
        n = txt.count(old)
        assert n == 1, '变异锚点命中 %d 次（期望 1）: %s' % (n, old[:60])
        txt = txt.replace(old, new)
    with open(path, 'wb') as f:
        f.write(txt.encode('utf-8'))
    return path, raw


def main(argv):
    pkg = argv[1] if len(argv) > 1 else 'v2555-us4noprep'
    mut = None
    for a in argv[2:]:
        if a.startswith('--mutant='):
            mut = a.split('=', 1)[1]
    m = load_suite()
    #   `CASES` 每行 = (name, n, m, d, k, r, dtype, ign, same, half, bx, by, bns)
    #   · 前 4 条 = 判题 c1 / c7 / c8 的**同族形状**（n <= 2048 ⇒ 真进 `RadiusSmallDirect`）
    #   · 中间 = `al` 边界（n=64 下界 / n=2048 上界 / n=65 / n=1000 非 2 幂 / n=2048 顶格）
    #   · `r=0` / `k=n` / `ignore_same` / 稀疏无命中 = 契约语义
    #   · 末例是 CSR 臂（让 run_suite 的“Sort32 活性”判据成立，RESULT 才有意义）
    m.CASES = [
        # name                       n     m    d  k    r   dtype ign same half bx by  bns
        ('v5-c1-n448-d3k8-f32',     448,   75, 3,  8, 6.0, 'f32', 0, False, 400, 1, 1, (1, 20)),
        ('v5-c1-n448-d3k8-f16',     448,   75, 3,  8, 6.0, 'f16', 0, False, 400, 1, 1, (1, 20)),
        ('v5-c7-n1025-d3k8-f16',   1025,   75, 3,  8, 6.0, 'f16', 0, False, 400, 1, 1, (1, 20)),
        ('v5-c8-n1770-d2k40-f16',  1770,   43, 2, 40, 6.0, 'f16', 0, False, 400, 1, 2, (1, 20)),
        ('v5-c8-n1770-d2k8-f32',   1770,   43, 2,  8, 6.0, 'f32', 0, False, 400, 1, 2, (1, 20)),
        ('v5-bd-n64-d2k8-f32',       64,   20, 2,  8, 6.0, 'f32', 0, False, 400, 1, 1, (1, 20)),
        ('v5-bd-n65-d2k8-f16',       65,   20, 2,  8, 6.0, 'f16', 0, False, 400, 1, 1, (1, 20)),
        ('v5-bd-n1000-d3k8-f32',   1000,   33, 3,  8, 6.0, 'f32', 0, False, 400, 1, 1, (1, 20)),
        ('v5-bd-n2048-d3k16-f32',  2048,   40, 3, 16, 6.0, 'f32', 0, False, 400, 1, 1, (1, 20)),
        ('v5-bd-n2048-d2k8-f16',   2048,   40, 2,  8, 6.0, 'f16', 0, False, 400, 1, 1, (1, 20)),
        ('v5-sm-r0-n448-d2k8',      448,   20, 2,  8, 0.0, 'f32', 0, False, 400, 1, 1, (1,)),
        ('v5-sm-fullk-n448-k64',    448,   20, 2, 64, 6.0, 'f32', 0, False, 400, 1, 1, (1,)),
        ('v5-sm-ign-n448-d2k8',     448,  448, 2,  8, 6.0, 'f32', 1, True,  400, 1, 1, (1,)),
        ('v5-sm-sparse-n448',       448,   20, 2,  8, 0.126, 'f32', 0, False, 400, 1, 1, (1,)),
        ('csr-k32-d2-f32',         4096,  512, 2, 32, 6.0, 'f32', 0, False, 400, 1, 1, (40,)),
    ]
    saved = None
    try:
        if mut:
            saved = apply_mutant(pkg, mut)
            print('[us4verify] MUTANT=%s 已注入本包 kernel（跑完逐字节还原），期望本门 **FAIL**' % mut)
        rc = m.main(['run_us4verify.py', pkg])
    finally:
        if saved is not None:
            path, raw = saved
            with open(path, 'wb') as f:
                f.write(raw)
            print('[us4verify] 已还原 %s（%d B）' % (os.path.relpath(path, ROOT), len(raw)))
    return rc


if __name__ == '__main__':
    sys.exit(main(sys.argv))
