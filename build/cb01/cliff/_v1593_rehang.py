# -*- coding: utf-8 -*-
"""把 `ops/radius/v1593-ybulk` **重挂到 `v940-c2vec`**，只保留 y 预填机制。

父包判题：`v1460-gmask` = 负结果（sid 6b079d3e85ad43bbe0b866a0，均分 −1.26，DD=3 灾难）
⇒ 血统改挂 `v940-c2vec`（kernel md5 `3FDCDA816CE866E4E122719D2524F237`）。

唯一变量：`op_kernel/radius.cpp` 里 **`RadiusGridScan` 的 y 预填循环**（v940 L1135–L1155：
每查询 `DD` 次 **GM 标量读**）→ 一次连续 `DataCopy` + fp16 一次 `Cast` + UB 标量读。

为什么不是上一版那个 `GatherMask` 压实形态：**v940 没有掩码缓冲 `pmsk`**（那是 v1460 新增的），
要复用就得自己造掩码 = 第二个变量，而 v1460 已被实测判负。⇒ 改用「DMA 落 UB 后标量读 UB」
（`DD × 14.8` vs 原 `DD × 80.4` cycle/查询），机制不依赖任何被证伪的父包构件、也不碰 `DD=3` 的除交错路径。

用法: python -B build/cb01/cliff/_v1593_rehang.py
"""
import hashlib
import io
import os
import shutil
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..'))
OPS = os.path.join(ROOT, 'ops', 'radius')
PAR = os.path.join(OPS, 'v940-c2vec')
PKG = os.path.join(OPS, 'v1593-ybulk')
PAR_MD5 = '3FDCDA816CE866E4E122719D2524F237'
PAR_BYTES = 134063
FILES = ['op_host/radius.cpp', 'op_kernel/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']


def h5(path):
    with open(path, 'rb') as f:
        return hashlib.md5(f.read()).hexdigest().upper()


# 父包 v940 L1135–L1155 原文（21 行，逐字；改一行都必须重抄）
MUST = [
    '        int64_t remain = 0;',
    '        for (int64_t q = 0; q < nq; ++q) {',
    '            if (FP16) {',
    '                // [v361] 走**原标量函数** RadiusHalf2Float（全 65536 输入与 numpy 逐位对拍过）',
    '                //   ⇒ y0/y1/y2 与标量基线逐位相同，也与 Cast(CAST_NONE) 逐位相同（fp16→fp32 无损）。',
    '                __gm__ uint16_t *yh = reinterpret_cast<__gm__ uint16_t *>(a.y) + (qbase + q) * DD;',
    '                qy0.SetValue((uint32_t)q, RadiusHalf2Float(yh[0]));',
    '                qy1.SetValue((uint32_t)q, RadiusHalf2Float(yh[1]));',
    '                if (DD == 3) { qy2.SetValue((uint32_t)q, RadiusHalf2Float(yh[2])); }',
    '            } else {',
    '                __gm__ float *yf = reinterpret_cast<__gm__ float *>(a.y) + (qbase + q) * DD;',
    '                qy0.SetValue((uint32_t)q, yf[0]);',
    '                qy1.SetValue((uint32_t)q, yf[1]);',
    '                if (DD == 3) { qy2.SetValue((uint32_t)q, yf[2]); }',
    '            }',
    '            qct.SetValue((uint32_t)q, 0u);',
    '            const bool fl = !canScan;',
    '            qfl.SetValue((uint32_t)q, fl ? 1u : 0u);',
    '            if (!fl) { ++remain; }',
    '        }',
    '        PipeBarrier<PIPE_ALL>();',
]

NEW = r'''        // ===== [v1593 · 唯一变量] y 预填：每查询 GM 标量读 ⇒「一次连续 DMA + Cast + UB 标量读」=====
        //   `AGENTS.md` §0.7-5 的串行操作计价（GM 标量读 **73** cycle/次、UB 标量访问 **7.4**）：
        //     旧：DD × 73（GM 读）+ DD × 7.4（qy* 标量写）≈ **DD × 80.4** cycle/查询
        //     新：DD × 7.4（UB 读）+ DD × 7.4（qy* 标量写）+ 每 chunk ≈ 2（一次 DMA + 一道屏障）⇒ **DD × 14.8 + 2**
        //   ⇒ DD=2 省 ≈ 129/查询、DD=3 省 ≈ 195/查询；c3 每核 37.5 条 ⇒ ≈ **2.7 µs**（约 −3.6%）。
        //   **形态逐字照抄本函数自己的 x 平面载入**（L1179–L1190：`nf8`/`nfh` 把长度补到 32 B 整数倍
        //   + `DataCopy` + 同一对 `MTE2_V(0)` + `Cast(CAST_NONE)`）⇒ GM 基址非 32 B 对齐不是问题
        //   （同一段代码天天在任意 `nbase` 上跑）；结构上等价于 `DataCopyPad(blockCount=1)`，只多读 ≤ 30 B。
        //   三个同步原语的选择（**不用 `MTE2_S`**）：本地 shim（冻结区，不许改）的 `HardEvent` 枚举里
        //   没有 `MTE2_S` ⇒ 用了本地六门就编不过。fp16 侧走 `MTE2_V` + `Cast` + `V_S`（三个都在 shim 里、
        //   也都在本函数里有真机先例）；fp32 侧只多一道 `PipeBarrier<PIPE_ALL>`（≈1.04 cycle，仅每 chunk 一次，
        //   与 `v1505-sqydma` 在同一位置的取法一致）。⚠️ 顺手更正 `v1505` 那句「全仓无 `MTE2_S` 先例」：
        //   `refs/others/code/op_kernel/pinv_compact.h` L24 就有（同平台实际提交的算子），只是 shim 没这个枚举。
        //   容量闸 `nfy <= NB*DD`：唯一不成立的是 `nq == QM == NB`（满块）⇒ 退回逐查询标量（原代码逐字节保留）。
        //   借用 `raw`/`rawH`：它们在块循环之前**没有任何读者**（本函数内只在 L1186/L1189 被块载入覆盖），
        //   预填之后紧跟 `PipeBarrier<PIPE_ALL>()` ⇒ 无 WAR 竞争、**UB 布局零位移**（不惩罚没碰的 shape）。
#if !NRC_GM_PLANE
        uint32_t yq0 = 0, ylen = 0, nfy = 0;
        bool ybulk = false;
        {
            ylen = (uint32_t)(nq * (int64_t)DD);
            const int64_t yal = (int64_t)(FP16 ? 15 : 7);       // 32 B 粒度：fp16 = 16 个 half、fp32 = 8 个 float
            nfy = (uint32_t)(((int64_t)ylen + yal) & ~yal);
            yq0 = (uint32_t)(qbase * DD);
            ybulk = (nfy <= (uint32_t)(NB * DD));               // raw/rawH 容量各 NB*DD 元素
            if (ybulk && FP16) {
                GlobalTensor<half> gyh;
                gyh.SetGlobalBuffer(reinterpret_cast<__gm__ half *>(a.y));
                DataCopy(rawH, gyh[yq0], nfy);
                SetFlag<HardEvent::MTE2_V>(0);
                WaitFlag<HardEvent::MTE2_V>(0);
                // CAST_NONE 与 RadiusHalf2Float 逐位相同（父包 L1138–L1139 注释已自证，全 65536 输入对拍过）
                Cast(raw, rawH, RoundMode::CAST_NONE, (int32_t)ylen);
                SetFlag<HardEvent::V_S>(0);                     // 向量写 raw -> 下面的标量 GetValue
                WaitFlag<HardEvent::V_S>(0);
            } else if (ybulk) {
                GlobalTensor<float> gyf;
                gyf.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(a.y));
                DataCopy(raw, gyf[yq0], nfy);
                // MTE2 -> 标量读：不用 `MTE2_S`（shim 无该枚举，冻结区不许改）⇒ 最强屏障兜底
                PipeBarrier<PIPE_ALL>();
            }
        }
#endif
        int64_t remain = 0;
        for (int64_t q = 0; q < nq; ++q) {
#if !NRC_GM_PLANE
            if (ybulk) {
                const uint32_t yb = (uint32_t)q * (uint32_t)DD;
                qy0.SetValue((uint32_t)q, raw.GetValue(yb + 0u));
                qy1.SetValue((uint32_t)q, raw.GetValue(yb + 1u));
                if (DD == 3) { qy2.SetValue((uint32_t)q, raw.GetValue(yb + 2u)); }
            } else
#endif
            if (FP16) {
                // [v361] 走**原标量函数** RadiusHalf2Float（全 65536 输入与 numpy 逐位对拍过）
                //   ⇒ y0/y1/y2 与标量基线逐位相同，也与 Cast(CAST_NONE) 逐位相同（fp16→fp32 无损）。
                __gm__ uint16_t *yh = reinterpret_cast<__gm__ uint16_t *>(a.y) + (qbase + q) * DD;
                qy0.SetValue((uint32_t)q, RadiusHalf2Float(yh[0]));
                qy1.SetValue((uint32_t)q, RadiusHalf2Float(yh[1]));
                if (DD == 3) { qy2.SetValue((uint32_t)q, RadiusHalf2Float(yh[2])); }
            } else {
                __gm__ float *yf = reinterpret_cast<__gm__ float *>(a.y) + (qbase + q) * DD;
                qy0.SetValue((uint32_t)q, yf[0]);
                qy1.SetValue((uint32_t)q, yf[1]);
                if (DD == 3) { qy2.SetValue((uint32_t)q, yf[2]); }
            }
            qct.SetValue((uint32_t)q, 0u);
            const bool fl = !canScan;
            qfl.SetValue((uint32_t)q, fl ? 1u : 0u);
            if (!fl) { ++remain; }
        }
        PipeBarrier<PIPE_ALL>();'''.split('\n')


def main():
    # ---- 0. 父包血统校验（硬要求：md5 + 字节数）----
    pk = os.path.join(PAR, 'op_kernel', 'radius.cpp')
    got, sz = h5(pk), os.path.getsize(pk)
    print('父包 v940-c2vec kernel md5 = %s  (%d B)' % (got, sz))
    assert got == PAR_MD5 and sz == PAR_BYTES, '父包 md5/字节数不符，停'

    # ---- 1. 整目录重建（旧 v1593 挂 v1460，已作废）----
    if os.path.isdir(PKG):
        print('旧 v1593-ybulk（挂 v1460）kernel md5 = %s  ⇒ 弃用'
              % h5(os.path.join(PKG, 'op_kernel', 'radius.cpp')))
        shutil.rmtree(PKG)
    os.makedirs(os.path.join(PKG, 'op_kernel'))
    os.makedirs(os.path.join(PKG, 'op_host'))
    for f in FILES:
        shutil.copyfile(os.path.join(PAR, f), os.path.join(PKG, f))
    print('已从 v940-c2vec 逐字节复制 %d 个文件' % len(FILES))

    # ---- 2. 唯一变量的外科手术 ----
    kp = os.path.join(PKG, 'op_kernel', 'radius.cpp')
    with io.open(kp, encoding='utf-8', newline='') as f:
        lines = f.read().split('\n')

    anchors = ['        int64_t remain = 0;',
               '        for (int64_t q = 0; q < nq; ++q) {',
               '            if (FP16) {']
    cand = [i for i, l in enumerate(lines) if l == anchors[0]]
    print('锚点候选行号 %s，按上下文筛' % [c + 1 for c in cand])
    hits = [i for i in cand
            if i + len(MUST) <= len(lines)
            and lines[i:i + 3] == anchors
            and any('RadiusHalf2Float(yh[0])' in lines[i + k] for k in range(3, 10))]
    assert len(hits) == 1, '上下文筛后剩 %d 处，停' % len(hits)
    i0 = hits[0]
    assert lines[i0:i0 + len(MUST)] == MUST, (
        '窗口与预期不符：\n' + '\n'.join('  L%d 期望 %r\n       实际 %r'
                                     % (i0 + j + 1, MUST[j], lines[i0 + j])
                                     for j in range(len(MUST)) if MUST[j] != lines[i0 + j]))

    out = lines[:i0] + NEW + lines[i0 + len(MUST):]
    txt = '\n'.join(out)
    assert '\r' not in txt, 'CRLF，停'
    with io.open(kp, 'w', encoding='utf-8', newline='\n') as f:
        f.write(txt)
    print('手术完成：删父包 %d 行（L%d–L%d），插 %d 行；总行 %d → %d'
          % (len(MUST), i0 + 1, i0 + len(MUST), len(NEW), len(lines), len(out)))
    print('新 kernel: %d B  md5 %s' % (os.path.getsize(kp), h5(kp)))
    for f in FILES:
        p = os.path.join(PKG, f)
        same = 'SAME' if h5(p) == h5(os.path.join(PAR, f)) else 'DIFF'
        print('  %-30s %-5s %7d B  %s' % (f, same, os.path.getsize(p), h5(p)))
    return 0


sys.exit(main())
