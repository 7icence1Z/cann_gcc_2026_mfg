# -*- coding: utf-8 -*-
"""打「上机一次性包」：把几个候选造表形态各装一个整包，让实例上的真编译器一次裁决。

变体（只差 `ix = e*DD*4` 这一张表的造法；`ixs` 三个都用已证实的 CreateVecIndex）：
  A v369A-cast   ：CreateVecIndex(fp32) → Muls(DD*4) → Cast(int32)   ← 主候选（第 159 炮要发的）
  B v369B-arith  ：ArithProgression(ix, 0, DD*4, NB)                 ← 若它有逐字签名，1 条指令搞定
  C v369C-safe   ：只向量化 ixs，ix 保持标量                          ← 退路（必然编过）
产物：build/npu/radius159.tar.gz（含 code/<变体>/* + remote_run_radius.sh）
"""
import hashlib
import io
import os
import shutil
import sys
import tarfile

sys.stdout.reconfigure(encoding='utf-8')

ROOT = r'D:\cann_gcc_2026_mfg'
SRC = os.path.join(ROOT, 'ops', 'radius', 'v369-idxtab')
STAGE = os.path.join(ROOT, 'build', 'npu', 'stage')
TARBALL = os.path.join(ROOT, 'build', 'npu', 'radius159.tar.gz')

# v369 里的 A 形态片段（要按变体替换的那一段）
A_BLOCK = """#if R369_TABLE_IX_VEC
    {
        LocalTensor<int32_t> ixi(TPosition::VECCALC, oIXB, (uint32_t)NB);   // ix 的 int32 同址视图
        CreateVecIndex(tt, 0.0f, (uint32_t)NB);
        Muls(tt, tt, (float)(DD * 4), (uint32_t)NB);
        Cast(ixi, tt, RoundMode::CAST_ROUND, (int32_t)NB);
    }
#else"""

B_BLOCK = """#if R369_TABLE_IX_VEC
    {
        LocalTensor<int32_t> ixi(TPosition::VECCALC, oIXB, (uint32_t)NB);   // ix 的 int32 同址视图
        ArithProgression(ixi, (int32_t)0, (int32_t)(DD * 4), (int32_t)NB);
    }
#else"""


def emit_variant(name, block):
    d = os.path.join(STAGE, 'code', name)
    if os.path.isdir(d):
        shutil.rmtree(d)
    shutil.copytree(SRC, d)
    kp = os.path.join(d, 'op_kernel', 'radius.cpp')
    with io.open(kp, encoding='utf-8', newline='') as f:
        s = f.read()
    if block is not None:
        if s.count(A_BLOCK) != 1:
            raise SystemExit('FATAL: A 片段在 %s 里出现 %d 次' % (name, s.count(A_BLOCK)))
        s = s.replace(A_BLOCK, block, 1)
    with io.open(kp, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)
    raw = s.encode('utf-8')
    print('  %-14s %6d B  md5=%s' % (name, len(raw), hashlib.md5(raw).hexdigest().upper()))
    return name


def main():
    if os.path.isdir(STAGE):
        shutil.rmtree(STAGE)
    os.makedirs(os.path.join(STAGE, 'code'))
    print('变体：')
    emit_variant('v369A-cast', A_BLOCK)
    emit_variant('v369B-arith', B_BLOCK)
    emit_variant('v369C-safe', None)          # 保留 v369 原样（含 A 代码），但用宏 0
    # C 变体：把宏默认值改成 0
    kp = os.path.join(STAGE, 'code', 'v369C-safe', 'op_kernel', 'radius.cpp')
    with io.open(kp, encoding='utf-8', newline='') as f:
        s = f.read()
    s = s.replace('#define R369_TABLE_IX_VEC 1', '#define R369_TABLE_IX_VEC 0', 1)
    with io.open(kp, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)
    raw = s.encode('utf-8')
    print('  %-14s %6d B  md5=%s' % ('v369C-safe*', len(raw), hashlib.md5(raw).hexdigest().upper()))

    for fn in ('remote_run_radius.sh', '00_env.sh'):
        shutil.copy2(os.path.join(ROOT, 'build', 'npu', fn), os.path.join(STAGE, fn))

    if os.path.isfile(TARBALL):
        os.remove(TARBALL)
    with tarfile.open(TARBALL, 'w:gz') as tf:
        for base, _dirs, files in os.walk(STAGE):
            for f in files:
                p = os.path.join(base, f)
                tf.add(p, arcname=os.path.relpath(p, STAGE))
    print('\ntarball = %s  (%d B)' % (TARBALL, os.path.getsize(TARBALL)))
    print('上传后在实例上：')
    print('  tar xzf radius159.tar.gz && cd stage && bash remote_run_radius.sh')


if __name__ == '__main__':
    main()
