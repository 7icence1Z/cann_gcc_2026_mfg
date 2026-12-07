# -*- coding: utf-8 -*-
# =====================================================================
# [v2251-us4-noh5] —— 止血包：撤掉 H5 的低 B（T82 真机 −7.03 的唯一根因）
#
# T82（`v2244-us4-combo`，sid 6b104b5985ad43bbe0f3614b）8/8 Pass、均分 31.33（基线 v2221 38.36）：
#   c1 7.067→9.803 / c2 7.260→8.833 / c7 7.307→9.717 / c8 7.290→10.293（+1.57 ~ +3.00 µs）
# 根因（lead 定位，已复核）：H5 把 µs 四格的块数压到 `15`（D=3）/`6`（D=2），
#   `nq = ceil(m/B)` 从 4（c1/c7）与 2（c2/c8）涨到 5，而 `RadiusSmallDirect` 的批宽
#   `Tb = min(4, NBB/as) = 4` ⇒ **单批裂成两批**，白付一整轮
#   `Adds/Mul/Add/CompareScalar/GatherMask/Cast/DMA`（真机 ≈ +2.5 µs/批）。
#
# 为什么不走 `Tb=8 + B=10`（lead 的问题 1，结论 = 账面不成立）：
#   · 可行性：c1/c7 的 `nvu = 448`（`v1030-rowvec/NOTES.md` L59 记录）⇒ `al=448`、`as=512`
#     ⇒ `NBB/as = 4096/512 = 8` ⇒ **Tb=8 恰好撑得住，且 0 新增 UB**（`d2`/`tt` 各 4096 float = 8×512）。
#   · 但收益：B=19 时 `nq=4` **本来就 ≤ 4 ⇒ 已是 1 批**，`Tb=8` 在 B=19 上零作用；它唯一解锁的是
#     `B=10`（`nq=8`）。B=19→10 在判题机两点 `t0(1)=3.547`/`t0(20)=5.090` 下只省
#     `9×0.0812 = 0.73 µs`，而多出的 4 条查询按 `c_q = 0.195 µs`（v2202 反解）要 `+0.78 µs`
#     ⇒ **净 +0.05（更慢）**。这一笔母包 H5 的注释（v2242 host L236-237）里**已经算过**，
#     H5 的错在于算出 `B* = sqrt(c_q·m/0.0812) ≈ 13.4` 之后**忽略了 `Tb=4` 的单批下限
#     `B ≥ ceil(m/4) = 19`**；`c2/c8` 取 B=6 用 Tb=8 的模型值也只有 −0.065 µs ⇒ 远低于发炮门 +0.5。
#
# 所以本包 = `v2244` **只撤 H5**：host 的 23 行低 B 覆盖块删掉 ⇒ host **逐字节回到 v2221**
# （已验证 `v2221 host` 与 `v2244 host` 的唯一差异就是这 23 行）。kernel 不动。
# =====================================================================
import hashlib
import io
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2244-us4-combo')     # 母包（含 mask + E1/E2/E3 + H7）
BASE = os.path.join(ROOT, 'ops', 'radius', 'v2221-s4pack-c4dma')  # host 回滚目标
DST = os.path.join(ROOT, 'ops', 'radius', 'v2251-us4-noh5')
FILES = ['op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
         'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']

SRC_KERNEL_MD5 = '02830d59f05c7339e214de80ce9f4a88'   # v2244 kernel
SRC_HOST_MD5 = 'e3ca48d683f9c0769fa0ba2cfec7bbed'     # v2244 host（= v2221 + H5）
BASE_HOST_MD5 = '3a9117f4cbec71b55c9dc38203abcd38'    # v2221 host（回滚目标）

H5_HEAD = '            // ===== [v2225 · H5] 新机身低 B 实测'
H5_NEXT = '            // ===== [v2098 · µs 四格降 B]'


def rd(p):
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        return f.read()


def wr(p, s):
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)


def md5(s):
    return hashlib.md5(s.encode('utf-8')).hexdigest()


def main():
    k = rd(os.path.join(SRC, FILES[0]))
    if md5(k) != SRC_KERNEL_MD5:
        raise SystemExit('[FATAL] v2244 kernel md5 = %s（期望 %s）' % (md5(k), SRC_KERNEL_MD5))
    h = rd(os.path.join(SRC, 'op_host/radius.cpp'))
    if md5(h) != SRC_HOST_MD5:
        raise SystemExit('[FATAL] v2244 host md5 = %s（期望 %s）' % (md5(h), SRC_HOST_MD5))
    hb = rd(os.path.join(BASE, 'op_host/radius.cpp'))
    if md5(hb) != BASE_HOST_MD5:
        raise SystemExit('[FATAL] v2221 host md5 = %s（期望 %s）' % (md5(hb), BASE_HOST_MD5))

    # 反证：从 v2244 host 里删掉 H5 块后，必须**逐字节**等于 v2221 host
    if h.count(H5_HEAD) != 1 or h.count(H5_NEXT) != 1:
        raise SystemExit('[FATAL] H5 块标记命中 %d / %d' % (h.count(H5_HEAD), h.count(H5_NEXT)))
    i0, i1 = h.index(H5_HEAD), h.index(H5_NEXT)
    stripped = h[:i0] + h[i1:]
    if md5(stripped) != BASE_HOST_MD5:
        raise SystemExit('[FATAL] 删掉 H5 块后 host 仍不等于 v2221（md5 %s）' % md5(stripped))
    print('反证通过：v2244 host − H5 块 == v2221 host（逐字节）')

    os.makedirs(DST, exist_ok=True)
    for f in FILES:
        os.makedirs(os.path.dirname(os.path.join(DST, f)), exist_ok=True)
    for f in FILES:
        if f == 'op_host/radius.cpp':
            wr(os.path.join(DST, f), hb)          # 回滚目标：v2221 原文件
        else:
            wr(os.path.join(DST, f), rd(os.path.join(SRC, f)))

    tot = 0
    for f in FILES:
        s = rd(os.path.join(DST, f))
        tot += len(s.encode('utf-8'))
        print('%-34s %7d B  md5 %s' % (f.replace('op_', ''), len(s.encode('utf-8')), md5(s)))
    print('total %d B（限 390000，余量 %d）' % (tot, 390000 - tot))
    print('CRLF=%d  PIPE_ALL=%d  PIPE_ALL@薄路径=%d  Gather@薄路径=%d  GatherMask(=%d'
          % (k.count('\r\n'), k.count('PipeBarrier<PIPE_ALL>'),
             sum(1 for i, ln in enumerate(k.split('\n'), 1)
                 if 'PipeBarrier<PIPE_ALL>' in ln and 2289 <= i <= 2930),
             len([1 for i, ln in enumerate(k.split('\n'), 1) if 'Gather(' in ln and 2289 <= i <= 2930]),
             k.count('GatherMask(')))
    for tok in ('K_MAX_SHAPE_DIM', 'PRINTF', 'getenv'):
        if tok in k or tok in hb:
            raise SystemExit('[FATAL] 命中违禁 %s' % tok)
    if tot >= 390000:
        raise SystemExit('[FATAL] 体积 %d 越 390000' % tot)
    print('OK')


if __name__ == '__main__':
    main()
