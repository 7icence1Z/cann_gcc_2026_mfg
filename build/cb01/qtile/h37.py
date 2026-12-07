# -*- coding: utf-8 -*-
"""build/cb01/qtile/h37.py —— 只回答一个问题：**判题密度下（h≈37 < k=64）批量路径触发几次？**

为什么必须单独跑：`build/v1032_pc.py` 的 `cells-c4like-dense64`（`half=4`）名字上写着
"reproduce h=37"，但 `cloud(half=4)` 是把 20000 点塞进 `[-2,2]` 的 0.005 格点上 ⇒ 单查询命中**上千**，
是 h≫k 的超稠密档，**不是判题密度**。实测 `bat=5856/6000`（97.6%）就来自它 —— 不能拿它当判题读数。
真正对齐判题的是 `h ≈ 37`（`build/cb01/qvs/REPORT.md` L102/L103：c4/c5 都是 h=37、k=64）。

h 由 `r` 与点云密度决定（h ∝ r²），因此本脚本用 `r=20.0` 在 `half=400 / n=20000` 上把 h 抬到 ~37 量级，
再扫 r ∈ {6, 12, 20, 28, 40} 看 `bat` 从 0 到 >0 的**翻越点**落在哪里 ——
翻越点高于判题 r ⇒ 判题上触发 0 次，本包值 ≈ 0（照实报）。

用法： python -B build\\cb01\\qtile\\h37.py
"""
import os
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cov  # noqa: E402  （复用同一套 TU 拼装 + 计数器解析；它自己有 __main__ 保护）

R_SWEEP = [6.0, 12.0, 20.0, 28.0, 40.0]


def main():
    exe, tu = cov.compose()
    print('== h37: 判题密度定点  %s ==' % os.path.basename(tu))
    print('（k=64 固定；h ∝ r²；判题 c4/c5 是 h=37 / k=64 ⇒ 本题问的是"h<k 时触发几次"）')
    for r in R_SWEEP:
        name = 'h37-r%g' % r
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = cov.AB.case_of(name, 20000, 6000, 2, 64, r, ign=False, dtype='f32',
                                seed=seed, same=False, half=400)
        out = os.path.join(cov.OUTD, 'h37.%s.txt' % name)
        raw, err = cov.AB.run(exe, c, out, 1)
        if raw is None:
            print('  %-12s 运行失败 %s' % (name, str(err)[:100]))
            continue
        tot, per = cov.parse(err)
        sq = sum(x['nq'] for x in per)
        bat = sum(x['bat'] for x in per)
        sca = sum(x['sca'] for x in per)
        print('  r=%-5g  Σnq=%-5d(m=6000) bat=%-6d sca=%-6d 批量覆盖=%6.2f%%  grp=%-5d %s'
              % (r, sq, bat, sca, 100.0 * bat / 6000.0, tot.get('grp', 0),
                 '⇒ 判题档不触发' if bat == 0 else '⇒ 触发'))
    print()
    print('读法：判题 c4/c5 的 h=37 落在"h<k"那一侧 ⇒ 只要翻越点对应的 h > 37，')
    print('      本包在判题机上触发次数就是 0，收益也必然是 0（不是"小"，是 0）。')
    return 0


if __name__ == '__main__':
    sys.exit(main())
