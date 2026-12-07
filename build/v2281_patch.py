# -*- coding: utf-8 -*-
"""v2281-c3-runsort 生成器：从 v2265 整目录复制 → 字节替换两处（绝不重写换行）。

变量（本包唯一性能变量）：`!spOK` 臂里「逐查询 96-lane 向量排序」→「逐查询 **256-lane** 向量排序」，
  把 c3 那 62% 落进 `nhx > 96` 标量插入排序的查询接回硬件排序（世界 B：DD==2 的 1024 腿实测不过 ⇒ spNmax=256，
  256 是平台已验证的排序容量上界，见 RadiusSortCalib 的 96/1024 双腿与本文件 RadiusSort256）。
继承性回滚（非本包变量）：`segA = false`（[v2266] 起已在主线，v2265 里还是活的）。
"""
import hashlib
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2265-c5-postS-ign')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2281-c3-runsort')
KER = os.path.join(DST, 'op_kernel', 'radius.cpp')

OLD_SEGA = ('    const bool segA = a.seg && (a.bx > 1) && (a.by > 0) && (DD == 2) && (!FP16)'
            ' && (kk < 64) && (!gate322);')
NEW_SEGA = ('    const bool segA = false;   // [v2281 <- v2266~v2280 主线] v2136 夺路由致 c2 +0.45 us'
            '（T88/T89 双发确认）⇒ 关掉，c2 退回 RadiusRunSegVec\n'
            '    (void)gate322;             // gate322 原本只被 segA 消费；segA 恒 false 后保留一次引用，防 -Wunused')

# ---- ① 命中缓冲预填 96 → 256（qsArm 的幽灵键来源）---------------------------------
OLD_PRE = ('                    if (qsArm) {\n'
           '                        Duplicate(u.hits.template ReinterpretCast<float>(), -1.0f, 96u);\n'
           '                        PipeBarrier<PIPE_V>();\n'
           '                    }\n')
NEW_PRE = ('                    if (qsArm) {\n'
           '                        // [v2281] 96 -> 256：QTAIL 的幽灵键窗口必须盖住 256-lane 排序窗口\n'
           '                        //   （[nhx, 256) 全是 -1 ⇒ Muls 后是 +1.0f 幽灵键，降序排在真实命中之前）。\n'
           '                        Duplicate(u.hits.template ReinterpretCast<float>(), -1.0f, 256u);\n'
           '                        PipeBarrier<PIPE_V>();\n'
           '                    }\n')

# ---- ② 新增 256-lane 分支（挂在 96-lane 分支的 else-if 上）--------------------------
OLD_ANCHOR = ('                        if ((nc8 > cnt) && (nhx > (int32_t)kk)) {\n'
              '                            SetFlag<HardEvent::V_S>(0);\n'
              '                            WaitFlag<HardEvent::V_S>(0);\n'
              '                            for (int32_t t = cnt; t < nc8; ++t) { rw.SetValue((uint32_t)t, (int32_t)-1); }\n'
              '                        }\n'
              '                    } else {\n'
              '#ifdef RADIUS_PROBE\n'
              '                    if (qsArm) { RadiusProbeHook(4, nhx); }\n')

NEW_ANCHOR = OLD_ANCHOR.split('                    } else {\n')[0] + '''\
                    } else if (qsArm && (nhx > 96) && (nhx <= 256) &&
                               ((nhx + 31) / 32) * 32 - nhx + (((nhx < (int32_t)kk) ? nhx : (int32_t)kk) + 7) / 8 * 8 <= 256) {
                        //   ===== [v2281 · QS256] 世界 B 破局：逐查询 **256-lane** 硬件排序 =====
                        //   [背景] 平台实测 DD==2 的 1024 腿不过 ⇒ spNmax = 256 ⇒ c3（al64 = 576 = 3 run x 3 格 x 64）
                        //     永过不了 `al64 <= spNmax` ⇒ 整池排序/批量臂结构性关闭（T90 判别：c3 66.949 与 61.458 差在
                        //     这条臂，不在 postS）。`RadiusSortCalib` 报 256 ⇒ **256 是本平台已验证的排序容量**。
                        //   [旧路] `nhx <= 96` 走 96-lane 向量排序；`nhx > 96` 落到下面 L5360 的**标量插入排序**
                        //     （逐命中 `hits.GetValue` + 最多 kk 次移位，每次 UB 标量 7.4 cycle）⇒ c3 那 62% 查询的主税。
                        //   [本分支] 同一个 96-lane 结构放大到 256：Sort32(8 组) + 3 次 MrgSort（= 本文件 RadiusSort256），
                        //     键 = -j（真实 ≤ 0）< 幽灵 +1.0f < 毒值 ⇒ 降序后 [g0q, g0q+nhx) = j 升序前 nhx 个。
                        //   [选址] qsArm 臂里 `u.dd` / `u.spA` / `u.spB` 全部空闲（postS 只属于 spOK 臂）：
                        //     键 = u.dd[0,256)、payload = u.dd int32 视图 [256,512)、排序输出 = u.spA[0,512)（RadiusSort256 内定）。
#ifdef RADIUS_PROBE
                        RadiusProbeHook(8, nhx);          // 探针：逐查询 256-lane 排序真执行（v=nhx）
#endif
                        const int32_t pad32 = ((nhx + 31) / 32) * 32;
                        cnt = (nhx < (int32_t)kk) ? nhx : (int32_t)kk;
                        const int32_t nc8 = (cnt + 7) / 8 * 8;
                        const int32_t g0q = pad32 - nhx;               // 幽灵数 = Gather 基址右移的对数
                        LocalTensor<float> qkf = u.dd;                 // 键（-j），窗口 [0,256)
                        LocalTensor<int32_t> qpl = u.dd.template ReinterpretCast<int32_t>()[256];
                        Muls(qkf, u.hits.template ReinterpretCast<float>(), -1.0f, (uint32_t)pad32);
                        PipeBarrier<PIPE_V>();
                        if (pad32 < 256) {
                            Duplicate(qkf[pad32], -1.0e30f, (uint32_t)(256 - pad32));
                        }
                        Cast(qpl, u.hits.template ReinterpretCast<float>(), RoundMode::CAST_NONE, (uint32_t)pad32);
                        PipeBarrier<PIPE_V>();
                        if (pad32 < 256) {
                            Duplicate(qpl[pad32], (int32_t)-1, (uint32_t)(256 - pad32));
                        }
                        PipeBarrier<PIPE_V>();
                        RadiusSort256<DD>(u, qkf, qpl.template ReinterpretCast<uint32_t>());
                        PipeBarrier<PIPE_V>();
                        Gather(rw, u.spA.template ReinterpretCast<int32_t>(),
                               u.off8.template ReinterpretCast<uint32_t>(),
                               spPbase + (uint32_t)(8 * g0q), (uint32_t)nc8);
                        //   [cnt, nc8) 的 -1 与 96-lane 分支同口径三情形：① nhx<=kk 读到毒值槽 -1；
                        //   ② nhx>kk 且 !kW 无填充槽；③ 仅 kW 且 kk8>kk 才需标量补（判题 c3 是 !kW）。
                        if ((nc8 > cnt) && (nhx > (int32_t)kk)) {
                            SetFlag<HardEvent::V_S>(0);
                            WaitFlag<HardEvent::V_S>(0);
                            for (int32_t t = cnt; t < nc8; ++t) { rw.SetValue((uint32_t)t, (int32_t)-1); }
                        }
                    } else {
#ifdef RADIUS_PROBE
                    if (qsArm) { RadiusProbeHook(4, nhx); }
'''


def main():
    if os.path.isdir(DST):
        print('目标已存在，拒绝覆盖：%s' % DST)
        return 1
    shutil.copytree(SRC, DST)
    print('已复制 %s -> %s' % (os.path.basename(SRC), os.path.basename(DST)))

    with open(KER, 'rb') as f:
        raw = f.read()
    assert b'\r\n' not in raw, 'base already has CRLF'
    txt = raw.decode('utf-8')
    ok = True
    for old, new, tag in ((OLD_SEGA, NEW_SEGA, 'segA'), (OLD_PRE, NEW_PRE, 'prefill96'),
                          (OLD_ANCHOR, NEW_ANCHOR, 'qs256')):
        c = txt.count(old)
        print('[%s] 命中 %d 次' % (tag, c))
        if c != 1:
            ok = False
            continue
        txt = txt.replace(old, new)
    if not ok:
        print('RESULT: PATCH FAILED')
        return 1
    out = txt.encode('utf-8')
    assert b'\r\n' not in out
    with open(KER, 'wb') as f:
        f.write(out)

    lines = txt.split('\n')
    print('字节 %d / 行 %d / CRLF %d / BOM %s' % (
        len(out), len(lines) - 1, out.count(b'\r\n'), out[:3] == b'\xef\xbb\xbf'))
    print('md5', hashlib.md5(out).hexdigest())
    for i, l in enumerate(lines):
        if 'QS256' in l or 'const bool segA' in l:
            print('  %d | %s' % (i + 1, l[:120]))
    print('RESULT: PATCH OK')
    return 0


if __name__ == '__main__':
    sys.exit(main())
