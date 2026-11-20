# -*- coding: utf-8 -*-
"""第 160 炮 v370-ixs：把 `RadiusGridScan` 的恒等表 ixs 从标量 SetValue 循环改成单人向量造表。

唯一变量 = `ixs` 的造法（`ix` 那张字节偏移表**保持标量不动**）。
第 159 炮 `v369-idxtab` 已判 Runtime Error（`Cast` int↔float 运行时不可用），本包不含任何 Cast。
"""
import hashlib
import io
import os
import shutil
import sys

sys.stdout.reconfigure(encoding='utf-8')

ROOT = r'D:\cann_gcc_2026_mfg'
SRC = os.path.join(ROOT, 'ops', 'radius', 'v368-bxone')
DST = os.path.join(ROOT, 'ops', 'radius', 'v370-ixs')

OLD = """    // [v358] 恒等表 ixs[e] = e（GatherMask 的 src）。标量建表 = v327 的真机形态；
    //   一次性、每核 2048 次 SetValue，相对稠密扫的 M·n 成本可忽略。
    for (uint32_t e = 0; e < (uint32_t)NB; ++e) { ixs.SetValue(e, (int32_t)e); }
"""

NEW = """    // ===== [v370 · 第 160 炮] 恒等表 ixs[e] = e **向量造表**（本炮唯一变量）=====
    // 病灶：原来是每核 NB 次标量 `SetValue`（DD=3 ⇒ NB=3840 次、DD=2 ⇒ NB=4864 次），
    //   与紧邻上方那张 `ix` 表合计 DD=3 是 7680 次、DD=2 是 9728 次标量 UB 写。
    // 定量：c1 每核只有 ~2 条查询，而它的全量扫按 40 核并行只值
    //   335550 对 ÷ 40 × 0.18 cycle ≈ 1510 cycle = 0.84 µs（占实测 39.6 µs 的 2.2%）
    //   ⇒ c1 是 **98% 固定税**；7680 次 × ~7.7 cycle / 1.803 GHz ≈ 33 µs 正对上这个固定税。
    //   本炮先摘掉其中一半（`ix` 那张没有已证实的无 Cast 造法，留给下一炮）。
    // 证据等级 [设备实证]：逐字同形 `CreateVecIndex(ixs,(int32_t)0,(uint32_t)NB)` 在
    //   `v342-densenb2048` L1076 / `v350-noprobe1` L1032 / `v351-gm-inplace` L1032 /
    //   `v354-al256` L1040 里都是**活代码**，且这四发的 **c1 全部 `Pass prec=1`**
    //   （`ixs` 当时由 `GatherMask` 真消费、索引数值正确）。
    //   （AGENTS §0 把这条记在 `v355-mkword-novec` 名下是引错：v355 恰好是**摘掉**它的那一发。）
    // 旁证：第 159 炮 `v369-idxtab` 带本行**编译通过**（判 `Runtime Error` 而非 `Compile Error`）。
    // 零风险论证：本行只把 NB 次标量 UB 写换成 1 条向量指令，写入的值逐元素相同（0..NB-1），
    //   且不新增任何 UB 空间、不改变任何槽地址 ⇒ 不存在"变慢"或"语义变化"的路径。
    CreateVecIndex(ixs, (int32_t)0, (uint32_t)NB);
"""


def main():
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    p_note = os.path.join(DST, 'NOTES.md')
    if os.path.isfile(p_note):
        os.remove(p_note)

    kp = os.path.join(DST, 'op_kernel', 'radius.cpp')
    with io.open(kp, encoding='utf-8', newline='') as f:
        src = f.read()
    n = src.count(OLD)
    if n != 1:
        raise SystemExit('FATAL: 目标片段出现 %d 次（要求恰好 1 次）' % n)
    out = src.replace(OLD, NEW, 1)
    with io.open(kp, 'w', encoding='utf-8', newline='\n') as f:
        f.write(out)

    raw = out.encode('utf-8')
    print('kernel bytes = %d   lines = %d' % (len(raw), out.count('\n') + 1))
    print('md5 = %s' % hashlib.md5(raw).hexdigest().upper())
    print('CRLF = %d   控制字符 = %d' % (raw.count(b'\r\n'),
          len([c for c in out if ord(c) < 0x20 and c not in '\n\t'])))
    print('ADDED bytes vs v368 = %+d' % (len(raw) - len(src.encode('utf-8'))))
    print('CreateVecIndex = %d   Cast( = %d   SetValue = %d'
          % (out.count('CreateVecIndex('), out.count('Cast('), out.count('.SetValue(')))


if __name__ == '__main__':
    main()
