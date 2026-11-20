# -*- coding: utf-8 -*-
"""第 161 炮 v371-ixarith：把 `ix`（字节偏移表）从标量循环改成 `ArithProgression<int32_t>`。

唯一变量 = `ix` 的造法（`ixs` 保持第 160 炮的 `CreateVecIndex`，扫距/写端/门控全不动）。
上一炮 v370 若 Pass，则本炮 = 两张表全部向量化。
"""
import hashlib
import io
import os
import shutil
import sys

sys.stdout.reconfigure(encoding='utf-8')

ROOT = r'D:\cann_gcc_2026_mfg'
SRC = os.path.join(ROOT, 'ops', 'radius', 'v370-ixs')
DST = os.path.join(ROOT, 'ops', 'radius', 'v371-ixarith')

OLD = """#if !NRC_GM_PLANE
    // 字节偏移表（只给 Gather 用；**保持 uint32**，这是第 140/144 炮真机证过的形态，不并为 int32）
    for (uint32_t e = 0; e < (uint32_t)NB; ++e) {
        ix.SetValue(e, e * (uint32_t)(DD * 4));
    }
#endif
"""

NEW = """#if !NRC_GM_PLANE
    // ===== [v371 · 第 161 炮] 字节偏移表 ix[e] = e*(DD*4) 改 **ArithProgression 向量造表**（唯一变量）=====
    // 原来：每核 NB 次标量 `SetValue`（DD=3 ⇒ 3840 次、DD=2 ⇒ 4864 次），与 ixs 那张合计 7680/9728 次。
    //   第 160 炮（v370）已把 ixs 那半摘掉，本炮摘剩下这半 ⇒ c1/c3/c7 的固定税全清。
    // 为什么不能沿用 ixs 的造法：`ix` 需要**乘以 DD*4**（8 或 12），
    //   而 (a) int32 `Muls` 第 157 炮真机 RE、(b) `Cast` int32↔fp32 第 159 炮真机 RE
    //   ⇒ 两条仿射路线都已关闭，只剩「原生等差生成」这一条。`ArithProgression` 的 stride 参数
    //   就是这个乘法，一条 API 直接给出 e*(DD*4)，**不经过浮点、不经过 Cast**。
    //
    // 证据等级 [上一届同平台逐字真机形态] —— 电力赛（Ascend 910B，与本赛同平台）三处，且**结尾正是 Gather**：
    //   `kernel_linalg_det_packed.h`     : AscendC::ArithProgression<int32_t>(signedOffsets, 0,
    //                                          static_cast<int32_t>(packedPitch * sizeof(float)), rows);
    //                                      AscendC::PipeBarrier<PIPE_V>();
    //                                      AscendC::Gather<float>(values, output[nextLocal], offsets, 0U, rows);
    //   `kernel_linalg_det_memory.h`     : ArithProgression<int32_t>(signedOffsets, …, 8U*sizeof(float), count) → Gather
    //   `resident_det.h`                 : ArithProgression<int32_t>(signedOffsets, …, pitch*sizeof(float), rows)  → Gather
    //   ⇒ 「ArithProgression 造字节偏移表 + Gather 消费」是本赛同平台的标准手法，不是本仓的发明。
    //
    // [签名] `ArithProgression<T>(dst, startValue, stride, count)`（Skill库 ascenc-api-best-practices 明文
    //   `ArithProgression<T>(dst, startValue, stride, count);`，且官方 CANN 案例逐字
    //   `ArithProgression<int32_t>(inLocal[...], 0, 1, this->totalLength);`）。
    // [必须 <int32_t>] 「aicore 禁止 float↔unsigned 转换，全 CANN 参考库 9 处调用 100% 用 <int32_t>；
    //   Gather 调用点再 .ReinterpretCast<uint32_t>()」⇒ 本行用 `<int32_t>`，沿用下方 `ix`（uint32 视图）喂 Gather。
    // [模板类型显式] 第 157 炮的经验：让编译器从字面量推模板会踩坑（`CreateVecIndex<T>` 的 T 从 firstValue 推）。
    //
    // 数值/对齐：NB=3840(DD=3)/4864(DD=2) 都是 8 的倍数 ⇒ NB*4 B 是 32 B 的整数倍，
    //   向量写粒度 32 B 不会溢出到相邻槽（AGENTS §4 第 1 条）。
    // 语义：[上一届同平台] 与旧标量写法逐元素相同（dst[e] = 0 + e*(DD*4)），int32 位型与 uint32 视图一致。
    // 代价：`ArithProgression` 在 count>8 时走「每轮 Adds 推进 64 元素 + 一道 PipeBarrier」的循环
    //   （CANN arithprogression_common_impl.h），NB=3840 ⇒ 约 60 轮 ≈ 0.2 µs 量级
    //   ⇒ 对原来 ~33 µs 的标量税是 150× 的相对差。
    {
        LocalTensor<int32_t> ixi(TPosition::VECCALC, oIXB, (uint32_t)NB);   // ix 的 int32 同址视图
        ArithProgression<int32_t>(ixi, (int32_t)0, (int32_t)(DD * 4), (int32_t)NB);
    }
#endif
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
    print('ADDED bytes vs v370 = %+d' % (len(raw) - len(src.encode('utf-8'))))
    print('ArithProgression = %d   CreateVecIndex = %d   SetValue = %d   Cast( = %d'
          % (out.count('ArithProgression('), out.count('CreateVecIndex('),
             out.count('.SetValue('), out.count('Cast(')))
    print('剩余 SetValue 全部在主循环里？  行号：')
    for i, s in enumerate(out.split('\n'), 1):
        if '.SetValue(' in s:
            print('  L%-5d %s' % (i, s.strip()[:110]))


if __name__ == '__main__':
    main()
