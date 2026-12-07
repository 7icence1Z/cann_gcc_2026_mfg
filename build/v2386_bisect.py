# -*- coding: utf-8 -*-
"""v2386-c4aos 的**构建器 + 逐变量二分器**（本文件就是该包的唯一生成入口）。

包内容 = `ops/radius/v2335-us4-fma` 的四文件逐字节副本，只改 `op_kernel/radius.cpp`。
四处改动各自独立、且各自可单独启用/关闭（`A1 A2 B1 B2 C D`）：

  A1/A2  阶段 3 直方图归约的「前缀和 + 预存」两条 op/行 → 一条/行（点/查询两张表）
  B1/B2 阶段 3 外写的 40 条单行 DataCopyPad → 1 条 2D      ‼ 默认**不启用**（见 NOTES §5）
  C      `u.ppz` 投毒在 DD==2 下是死写                                  ⇒ 整条删（每核 −27）
  D      D=2 距离链的「平面拼接」：2 条 Mul → 1 条                      ⇒ 每批 −1（每核 −27）

用法：
  python -X utf8 -B build/v2386_bisect.py A1 A2 C D     # 交付态（默认推荐）
  python -X utf8 -B build/v2386_bisect.py A1 A2         # 只开直方图归约
  python -X utf8 -B build/v2386_bisect.py D             # 只开距离链
  python -X utf8 -B build/v2386_bisect.py none          # 全关（= 基线自检）
  python -X utf8 -B build/v2386_bisect.py all           # 含 B1/B2（仅作病历，勿交付）

⚠️ 本脚本会**覆盖** `ops/radius/v2386-c4aos/op_kernel/radius.cpp`。包已交付后别再跑。
"""
import io
import os
import subprocess
import sys

ROOT = r'D:\cann_gcc_2026_mfg'
PKG = os.path.join(ROOT, 'ops', 'radius', 'v2386-c4aos')
BASE = os.path.join(ROOT, 'ops', 'radius', 'v2335-us4-fma')
KREL = os.path.join('op_kernel', 'radius.cpp')

# ===== A1 · 点直方图（gPH）：40 行的「Adds 预存 + Add 累加」合并成「就地链式 Add」 =====
PREFIX_OLD = '''            Duplicate(u.cAcc, 0.0f, (uint32_t)sLen);              // running sum
            PipeBarrier<PIPE_V>();
            // 保存每核 pre 到 u.hblk[40*sLen + r*sLen]（40*64*2 = 5120 <= 8192 floats，不碰 u.dd）
            for (int32_t r = 0; r < 40; ++r) {
                LocalTensor<float> dstPre = u.hblk[(uint32_t)((40 + r) * sLen)];
                LocalTensor<float> srcRow = u.hblk[(uint32_t)(r * sLen)];
                Adds(dstPre, u.cAcc, 0.0f, (uint32_t)sLen);
                PipeBarrier<PIPE_V>();
                Add(u.cAcc, u.cAcc, srcRow, (uint32_t)sLen);
                PipeBarrier<PIPE_V>();
            }
            // row 0 放 tot（core 0 的 pre 恒为 0），row 1..39 放 core 1..39 的 pre
            Adds(u.hblk[(uint32_t)(40 * sLen)], u.cAcc, 0.0f, (uint32_t)sLen);'''

PREFIX_NEW = '''            Duplicate(u.cAcc, 0.0f, (uint32_t)sLen);              // pre_0 = 0（链式前缀和的起点）
            PipeBarrier<PIPE_V>();
            // ===== [v2386-A · 前缀和就地链式] 每行 2 条 op → 1 条 =====
            //   父包每行：`Adds(dstPre, cAcc, 0, sLen)`（把 running sum 拷进预存区）+ `Add(cAcc, cAcc, row)`
            //   ⇒ 40 行 = 40 Adds + 40 Add + 1 Adds(tot) = 81 条，且**整条链深 80**。
            //   本包：pre_{r+1} = pre_r + row_r 直接落到 row (41+r) ⇒ 39 Add + 1 Add(tot) = 40 条，
            //   链深 40（顺带把这段串行依赖深度**砍半**）。
            //   求和序逐位不变：pre_{r+1} = ((…((0 + row_0) + row_1) …) + row_r)，左结合、操作数同序、
            //   无重结合、无融合乘加 ⇒ 与父包 `u.cAcc` 的累加结果**逐 bit 相同**（已过 34/34 全量扫 golden）。
            for (int32_t r = 0; r < 39; ++r) {
                LocalTensor<float> dstPre = u.hblk[(uint32_t)((41 + r) * sLen)];
                LocalTensor<float> srcPre = (r == 0) ? u.cAcc : u.hblk[(uint32_t)((40 + r) * sLen)];
                Add(dstPre, srcPre, u.hblk[(uint32_t)(r * sLen)], (uint32_t)sLen);
                PipeBarrier<PIPE_V>();
            }
            // row 0 放 tot（core 0 的 pre 恒为 0），row 1..39 放 core 1..39 的 pre
            Add(u.hblk[(uint32_t)(40 * sLen)], u.hblk[(uint32_t)(79 * sLen)],
                u.hblk[(uint32_t)(39 * sLen)], (uint32_t)sLen);'''

# ===== A2 · 查询直方图（gQH）：与 A1 同构（`u.qAcc` 版） =====
QPREFIX_OLD = '''            for (int32_t r = 0; r < 40; ++r) {
                LocalTensor<float> dstPre = u.hblk[(uint32_t)((40 + r) * sLen)];
                LocalTensor<float> srcRow = u.hblk[(uint32_t)(r * sLen)];
                Adds(dstPre, u.qAcc, 0.0f, (uint32_t)sLen);
                PipeBarrier<PIPE_V>();
                Add(u.qAcc, u.qAcc, srcRow, (uint32_t)sLen);
                PipeBarrier<PIPE_V>();
            }
            Adds(u.hblk[(uint32_t)(40 * sLen)], u.qAcc, 0.0f, (uint32_t)sLen);'''

QPREFIX_NEW = '''            // ===== [v2386-A · 同上，查询直方图] 每行 2 op → 1 op，链深 80 → 40 =====
            for (int32_t r = 0; r < 39; ++r) {
                LocalTensor<float> dstPre = u.hblk[(uint32_t)((41 + r) * sLen)];
                LocalTensor<float> srcPre = (r == 0) ? u.qAcc : u.hblk[(uint32_t)((40 + r) * sLen)];
                Add(dstPre, srcPre, u.hblk[(uint32_t)(r * sLen)], (uint32_t)sLen);
                PipeBarrier<PIPE_V>();
            }
            Add(u.hblk[(uint32_t)(40 * sLen)], u.hblk[(uint32_t)(79 * sLen)],
                u.hblk[(uint32_t)(39 * sLen)], (uint32_t)sLen);'''

# ===== B1/B2 · 外写 40 条单行 DataCopyPad → 1 条 2D（默认不启用，见 NOTES §5） =====
WB_OLD = '''            for (int32_t r = 0; r < 40; ++r) {
                DataCopyPad(gPH[(uint32_t)(r * C + c0)], u.hblk[(uint32_t)((40 + r) * sLen)],
                            {1u, sB, 0u, 0u, 0u});
            }'''
WB_NEW = '''            // [v2386-B] 40 条单行 → 1 条 2D（与上面 GM→UB 读法逐参数镜像：srcStride=0 / dstStride=gapB）
            DataCopyPad(gPH[(uint32_t)c0], u.hblk[(uint32_t)(40 * sLen)],
                        {(uint16_t)40u, sB, 0u, gapB, 0u});'''

QWB_OLD = '''            for (int32_t r = 0; r < 40; ++r) {
                DataCopyPad(gQH[(uint32_t)(r * C + c0)], u.hblk[(uint32_t)((40 + r) * sLen)],
                            {1u, sB, 0u, 0u, 0u});
            }'''
QWB_NEW = '''            DataCopyPad(gQH[(uint32_t)c0], u.hblk[(uint32_t)(40 * sLen)],
                        {(uint16_t)40u, sB, 0u, gapB, 0u});'''

# ===== C · DD==2 下 `u.ppz` 投毒是死写 =====
POISON_OLD = '''            Duplicate(u.ppz, POISON, al);'''
POISON_NEW = '''            // ===== [v2386-C · 死写] `u.ppz` 在 D=2 全程只当 scratch，且每处读之前都有写 =====
            //   L5066 Cast 写 → L5068/5069 Gather 读；L5589 写 → L5591 读；L5603 写 → L5605 读；
            //   `src = … : u.ppz`（距离链）与池装填 `DataCopyPad(u.ppz[wr], gSZ…)` 都只在 DD==3 命中。
            //   `DD` 是模板参数 ⇒ D=2 实例化里整条消失（每核 −27 条 Duplicate），D=3 逐字节不动。
            if (DD != 2) { Duplicate(u.ppz, POISON, al); }'''

# ===== D · D=2 距离链「平面拼接」=====
FOLD_OLD = '''                    for (int32_t d = 0; d < DD; ++d) {
                        auto src = (d == 0) ? u.ppx : ((d == 1) ? u.ppy : u.ppz);
                        auto tgt = (d == 0) ? dB : tB;
                        for (int32_t ts = 0; ts < nb; ++ts) {
                            const float y = u.qcb.GetValue((uint32_t)(d * RadiusCsrUB<DD>::qblk + q + ts));
                            Adds(tgt[ts * as], src, -y, al);
                        }
                        PipeBarrier<PIPE_V>();
                        Mul(tgt, tgt, tgt, (uint32_t)w);
                        PipeBarrier<PIPE_V>();
                        if (d) { Add(dB, dB, tgt, (uint32_t)w); PipeBarrier<PIPE_V>(); }
                    }'''

FOLD_NEW = '''                    // ===== [v2386-D · D=2 平面拼接] 2 条 Mul → 1 条 Mul（每批 −1 条；每核 Σ批 ≈ 26.5 ⇒ −27）=====
                    //   父包按 d 两轮：`Mul(dB,w)` → `Mul(tB,w)` → `Add(dB,dB,tB,w)`。
                    //   `as == al` 且槽号 ts ∈ [0,nb) ⇒ x 差分占满 [0,w)，把 y 差分写进 `dB[w + ts*as]`
                    //   就正好紧接 x 段之后（`u.dd` 与 `u.tmp` 相邻、各 `pcap` lane，`2w <= 2*pcap` 由
                    //   `nb <= pcap/as` 保证）⇒ 平方与跨平面累加各并成一条宽 op。
                    //   求和序逐位不变：lane i 仍是 `(x_i-qx)^2 + (y_i-qy)^2`，`Add` 的两个操作数与父包
                    //   同侧同序（dx² 在前、dy² 在后），无重结合、无融合乘加。DD==3 走原路，逐字节不动。
                    if (DD == 2) {
                        for (int32_t ts = 0; ts < nb; ++ts) {
                            const float qx = u.qcb.GetValue((uint32_t)(q + ts));
                            const float qy = u.qcb.GetValue((uint32_t)(RadiusCsrUB<DD>::qblk + q + ts));
                            Adds(dB[ts * as], u.ppx, -qx, al);
                            Adds(dB[w + ts * as], u.ppy, -qy, al);
                        }
                        PipeBarrier<PIPE_V>();
                        Mul(dB, dB, dB, (uint32_t)(2 * w));
                        PipeBarrier<PIPE_V>();
                        Add(dB, dB, dB[w], (uint32_t)w);
                        PipeBarrier<PIPE_V>();
                    } else {
                    for (int32_t d = 0; d < DD; ++d) {
                        auto src = (d == 0) ? u.ppx : ((d == 1) ? u.ppy : u.ppz);
                        auto tgt = (d == 0) ? dB : tB;
                        for (int32_t ts = 0; ts < nb; ++ts) {
                            const float y = u.qcb.GetValue((uint32_t)(d * RadiusCsrUB<DD>::qblk + q + ts));
                            Adds(tgt[ts * as], src, -y, al);
                        }
                        PipeBarrier<PIPE_V>();
                        Mul(tgt, tgt, tgt, (uint32_t)w);
                        PipeBarrier<PIPE_V>();
                        if (d) { Add(dB, dB, tgt, (uint32_t)w); PipeBarrier<PIPE_V>(); }
                    }
                    }'''

EDITS = [
    ('A1', PREFIX_OLD, PREFIX_NEW),    # 点直方图前缀和
    ('A2', QPREFIX_OLD, QPREFIX_NEW),  # 查询直方图前缀和
    ('B1', WB_OLD, WB_NEW),            # 点直方图外写 2D 合并（未启用）
    ('B2', QWB_OLD, QWB_NEW),          # 查询直方图外写 2D 合并（未启用）
    ('C', POISON_OLD, POISON_NEW),     # ppz 死写
    ('D', FOLD_OLD, FOLD_NEW),         # D=2 距离链平面拼接
]

SHIP = ['A1', 'A2', 'C', 'D']


def build(keys):
    b = io.open(os.path.join(BASE, KREL), 'rb').read()
    txt = b.decode('utf-8')
    for k, old, new in EDITS:
        if k not in keys:
            continue
        n = txt.count(old)
        if n != 1:
            print('!! %s 命中 %d 次（期望 1）' % (k, n))
            return False
        txt = txt.replace(old, new)
    out = txt.encode('utf-8')
    assert out.count(b'\r\n') == 0, 'CRLF'
    with io.open(os.path.join(PKG, KREL), 'wb') as f:
        f.write(out)
    print('[built] %s  (%d B)' % ('+'.join(sorted(keys)) if keys else 'none', len(out)))
    return True


def run(tag):
    r = subprocess.run([sys.executable, '-X', 'utf8', '-B',
                        os.path.join(ROOT, 'build', 'laneprobe.py'), 'v2386-c4aos'],
                       cwd=ROOT, capture_output=True, text=True, encoding='utf-8',
                       errors='replace')
    print('===== [%s] =====' % tag)
    for ln in (r.stdout or '').split('\n'):
        s = ln.strip()
        if s.startswith('c4-') or s.startswith('c6-') or s.startswith('DIFF'):
            print('   ', s[:118])
        elif '指令=' in s:
            print('   ', s[-72:])


if __name__ == '__main__':
    args = sys.argv[1:]
    if not args or args == ['ship']:
        keys = SHIP
    elif args == ['none']:
        keys = []
    elif args == ['all']:
        keys = [k for k, _, _ in EDITS]
    else:
        keys = args
    if build(set(keys)):
        run('+'.join(sorted(keys)) if keys else 'none')
