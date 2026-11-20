# -*- coding: utf-8 -*-
"""生成第 159 炮包 v369-idxtab：把 RadiusGridScan 的两张索引表从标量 SetValue 循环改成向量造表。

唯一变量 = 「造表方式」。扫距、写端、进臂门、UB 布局（新增 0 字节）全部逐字节不动。

宏 R369_TABLE_IX_VEC：
  1（默认）= ixs 与 ix 都向量化
  0        = 只向量化 ixs（退路；ix 保持标量）
"""
import hashlib
import io
import os
import shutil
import sys

sys.stdout.reconfigure(encoding='utf-8')

ROOT = r'D:\cann_gcc_2026_mfg'
SRC = os.path.join(ROOT, 'ops', 'radius', 'v368-bxone')
DST = os.path.join(ROOT, 'ops', 'radius', 'v369-idxtab')

OLD = """#if !NRC_GM_PLANE
    // 字节偏移表（只给 Gather 用；**保持 uint32**，这是第 140/144 炮真机证过的形态，不并为 int32）
    for (uint32_t e = 0; e < (uint32_t)NB; ++e) {
        ix.SetValue(e, e * (uint32_t)(DD * 4));
    }
#endif
    PipeBarrier<PIPE_ALL>();
    // [v358] 恒等表 ixs[e] = e（GatherMask 的 src）。标量建表 = v327 的真机形态；
    //   一次性、每核 2048 次 SetValue，相对稠密扫的 M·n 成本可忽略。
    for (uint32_t e = 0; e < (uint32_t)NB; ++e) { ixs.SetValue(e, (int32_t)e); }
"""

NEW = """// ===== [v369 · 第 159 炮] 索引表**向量造表**（本炮唯一变量）=====
// 病灶（本处两个标量 `SetValue` 循环，每核一次）：
//   DD=3 ⇒ NB=3840 ⇒ 2×3840 = 7680 次标量 UB 写；DD=2 ⇒ NB=4864 ⇒ 9728 次。
// 定量：c1 每核只有 ~2 条查询、扫距近零，实测仍 39.6 µs；7680 次 × ~7.7 cycle / 1.803 GHz ≈ 33 µs
//       ⇒ **c1/c7 的主要耗时就是这两张表**（c7 同 NB、fp16 少一半 DMA ⇒ 34.4 µs，差 5 µs 自洽）。
//       c3（DD=2 ⇒ 9728 次）同型号 ≈ 42 µs，占它 92.8 µs 的一小半。
// 证据等级：
//   ① `CreateVecIndex(ixs,(int32_t)0,(uint32_t)NB)` 对 `LocalTensor<int32_t>` 这一逐字形态，
//      由第 152 炮 `v355-mkword-novec` **8/8 Pass 的活代码**在真机跑过（AGENTS §0 登记）；
//   ② `Cast` 由本包 fp16 臂跑过（第 155/158 炮 8/8 Pass，`Cast(raw,rawH,CAST_NONE,...)`）；
//   ③ `Muls`(fp32) 是本包最常用的向量原语之一。
// 与第 157 炮 RE 划清：**不再用** int32 `Muls`、也不再用 `ReinterpretCast<int32_t>` 造表；
//   `ix` 走 fp32 中间量 —— 值域 e*(DD*4) ≤ 4864*8 = 38912 / 3840*12 = 46080，全在 fp32 整数精确域内
//   ⇒ `Muls` + `CAST_RINT` **零舍入误差**（是恒等变换，不是近似）。
// 布局：`tt`（oTT，NB 个 float）在建表期空闲，借它当 fp32 中间量 ⇒ **UB 一个字节都不加**
//   （ubEnd 与第 158 炮逐字节相同 ⇒ 不会触发 §5 第 5 条的"体积惩罚未碰格"）。
// 证据分档（逐条标，不许混）：
//   [设备实证] `CreateVecIndex(LocalTensor<int32_t>, (int32_t)0, (uint32_t)NB)` —— 逐字同形在
//     `v342-densenb2048` L1076 / `v350` L1032 / `v351` L1032 / `v354` L1040 里是**活代码**，
//     且 `v342` 的 c1 = `Pass prec=1`（ixs 当时由 `GatherMask` 真消费、数值正确）
//     ⇒ 本行不是"未跑过的原语"。AGENTS §0 把它记在 `v355` 名下是引错：v355 恰好是**摘掉**它的那发。
//   [设备实证] `Muls`(fp32) —— 本包用得最多的向量原语。
//   [一手文档] `Cast` 的 int32↔float 这一对：`API_CHEATSHEET.md` L256 就是
//     `Cast<float,int32_t,false>(one, ReinterpretCast<int32_t>(), RoundMode::CAST_NONE, ...)`。
//   [⚠ 未上过真机] 本炮唯一未知项 = `Cast` 的 **float→int32** 方向（L256 是 int32→float，反向无逐字先例）。
//     数值上是**恒等变换**：e*(DD*4) ≤ 3840*12 = 46080，全在 fp32 整数精确域内 ⇒ 任何舍入模式都给同一值。
//   [枚举] 只能用 `CAST_RINT`（全仓 44 次）/`CAST_NONE`（31 次）；**`CAST_ROUND` 零命中，不许用**。
#ifndef R369_TABLE_IX_VEC
#define R369_TABLE_IX_VEC 1
#endif
    CreateVecIndex(ixs, (int32_t)0, (uint32_t)NB);          // [设备实证] ixs[e] = e
#if !NRC_GM_PLANE
#if R369_TABLE_IX_VEC
    {
        LocalTensor<int32_t> ixi(TPosition::VECCALC, oIXB, (uint32_t)NB);   // ix 的 int32 同址视图
        Cast(tt, ixs, RoundMode::CAST_NONE, (uint32_t)NB);                  // [文档 L256] int32 → fp32，e 精确
        Muls(tt, tt, (float)(DD * 4), (uint32_t)NB);                        // [设备实证] tt = e*(DD*4)，精确
        Cast(ixi, tt, RoundMode::CAST_RINT, (uint32_t)NB);                  // [未验] fp32 → int32，值必为整数
    }
#else
    // 退路：ix 保持标量造表（只有 ixs 向量化）
    for (uint32_t e = 0; e < (uint32_t)NB; ++e) {
        ix.SetValue(e, e * (uint32_t)(DD * 4));
    }
#endif
#endif
    PipeBarrier<PIPE_ALL>();
"""


def main():
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    # 去掉从上游继承的 NOTES（本炮要写自己的）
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
    print('CRLF = %d   非 ASCII-LF 控制字符 = %d'
          % (raw.count(b'\r\n'), len([c for c in out if ord(c) < 0x20 and c not in '\n\t'])))
    print('SetValue 剩余次数(全文件) = %d' % out.count('.SetValue('))
    print('CreateVecIndex 出现 = %d 次' % out.count('CreateVecIndex('))
    print('ADDED bytes vs v368 = %+d' % (len(raw) - len(src.encode('utf-8'))))


if __name__ == '__main__':
    main()
