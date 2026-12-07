# -*- coding: utf-8 -*-
"""**本包专用**的门禁运行器：把四道常设门禁跑在 `v1861-us4-gm12` 上，且**不改任何既有文件**。

## 为什么需要它

`v1861-us4-gm12` 的 `DD==2` 分支用的是官方 **`GatherMask` 内置固定模式重载**

    GatherMask(dst, src, uint8_t src1Pattern, bool reduceMode, uint32_t mask,
               GatherMaskParams, uint64_t &rsvdCnt)

而冻结的本地 shim `build/research/2dtile/shim2dt.h` 只实现了「用户 Tensor 掩码 + `reduceMode`」那一个重载
（判题机上两个重载都来自 CANN 头，不需要我们补；**提交的 4 个文件里没有、也不许有**这个桩）。
⇒ 四道常设门禁（`_suite_vec` / `_suite_cells` / `_suite_seg` / `v1032_pc`）直接用会卡在
`error: no matching function for call to 'GatherMask(...)'`，**与内核逻辑无关**。

## 做法（零落盘改动到冻结区）

1. 读冻结 shim，在**内存里**接上那份缺失的重载（官方 L196–L215 模式表 / L221–L239 Normal 语义 /
   L273–L275 `rsvdCnt` / L378–L450 官方样例），写到 `build/v1861_us4/_shim_gm12.h`（本脚本自有的生成物）；
2. 把目标门禁脚本的源码读进内存、切掉尾部 `sys.exit(main())`、`exec` 到一个独立命名空间；
3. 只改该命名空间里的 `ab.SHIM` → 上面那份补丁 shim，`OUTD` → `build/v1861_us4/_gate/<脚本名>`；
4. 调它的 `main()`。**既有脚本一个字节都没动**（无 `open(...,'w')` 指向它们）。

## 用法

    python -X utf8 -B build/v1861_us4/run_gate.py build/_suite_vec.py    v1861-us4-gm12
    python -X utf8 -B build/v1861_us4/run_gate.py build/_suite_cells.py  v1861-us4-gm12
    python -X utf8 -B build/v1861_us4/run_gate.py build/_suite_seg.py    v1861-us4-gm12
    python -X utf8 -B build/v1861_us4/run_gate.py build/v1032_pc.py      v1861-us4-gm12 20
    python -X utf8 -B build/v1861_us4/run_gate.py build/v1032_pc.py      v1861-us4-gm12 40

⚠️ 这只补「能不能编译」。补丁 shim 的语义是按官方文档逐条实现的，**它证不了真机**；
   真机行为仍由判题机读数说话（AGENTS §7：仿真只能证语义，不许当性能证据）。
"""
import io
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
SHIM_SRC = os.path.join(ROOT, 'build', 'research', '2dtile', 'shim2dt.h')

# 冻结 shim 里「Count 模式 GatherMask」的结尾（唯一）
ANCHOR = '    selectCnt = (uint64_t)w;\n}\n'

STUB = r'''    selectCnt = (uint64_t)w;
}

// ===== [v1861_us4 · 本地门禁补丁，**仅本机**；不进提交面、不改冻结文件] =====
//   官方「内置固定模式」GatherMask 重载（`src1Pattern` 取 1..7）。
//   语义出处：`build/cb01/root/_api_GatherMask.txt`
//     · L196–L215：内置固定模式表。1 = 0101…（取偶数索引）；2 = 1010…（取奇数索引）；
//       3~6 = 每 4 个取 1 个；7 = 全取。
//     · L221–L239：`reduceMode = false` 即 Normal 模式 ⇒ 每个 repeat 吃 256 Bytes
//       （T = float ⇒ 64 个元素），dst 得 32 个元素；`mask` 无效（建议 0）。
//     · L226：`src0BlockStride` / `src0RepeatStride` 的单位都是 32 B 的 DataBlock。
//     · L273–L275：`rsvdCnt` = 筛选后保留的元素个数（= dst 里真正被写的个数）。
//   ⚠️ 位置参数：本 TU 的 `GatherMaskParams` 是 shim 的 4 成员结构体，成员名与官方不同
//      （shim: src1Pattern/src0BlockStride/src0RepeatStride/src1RepeatStride，
//        官方: src0BlockStride/repeatTimes/src0RepeatStride/src1RepeatStride）
//      ⇒ 内核源码里的 `{1, greps, 8, 0}` 在两边**按位置**一一对应。
template <typename T>
inline void GatherMask(LocalTensor<T> dst, const LocalTensor<T> &src, uint8_t src1Pattern,
                       bool reduceMode, uint32_t mask, GatherMaskParams p, uint64_t &rsvdCnt) {
    ++g_n_vec; ++g_n_gmsk;
    if (reduceMode || (mask != 0u) || (src1Pattern < 1u) || (src1Pattern > 7u) ||
        (p.src1Pattern != 1u) || (p.src0RepeatStride == 0u) ||
        (p.src0BlockStride == 0u) || (p.src1RepeatStride != 0u)) {
        fprintf(stderr,
                "G12ARG pat=%u red=%d mask=%u s0b=%u rep=%u s0r=%u s1r=%u\n",
                (unsigned)src1Pattern, (int)reduceMode, mask, (unsigned)p.src1Pattern,
                (unsigned)p.src0BlockStride, (unsigned)p.src0RepeatStride,
                (unsigned)p.src1RepeatStride);
    }
    const uint32_t rep = (uint32_t)p.src0BlockStride;              // 官方第 2 成员 repeatTimes
    const uint32_t adv = (uint32_t)p.src0RepeatStride * 8u;        // DataBlock -> 元素
    uint32_t w = 0u;
    for (uint32_t r = 0u; r < rep; ++r) {
        const uint32_t base = r * adv;
        for (uint32_t i = 0u; i < 64u; ++i) {
            bool take;
            if (src1Pattern == 1u)      { take = ((i & 1u) == 0u); }
            else if (src1Pattern == 2u) { take = ((i & 1u) == 1u); }
            else if (src1Pattern == 7u) { take = true; }
            else                        { take = ((i & 3u) == (uint32_t)(src1Pattern - 3u)); }
            if (take) { dst.p[w++] = src.p[base + i]; }
        }
    }
    rsvdCnt = (uint64_t)w;
}
'''


def make_shim():
    with io.open(SHIM_SRC, encoding='utf-8', newline='') as f:
        src = f.read()
    if src.count(ANCHOR) != 1:
        raise SystemExit('shim 锚点不唯一（冻结文件被改过？）: %d' % src.count(ANCHOR))
    out = os.path.join(HERE, '_shim_gm12.h')
    with io.open(out, 'w', encoding='utf-8', newline='\n') as f:
        f.write(src.replace(ANCHOR, STUB))
    return out


def main():
    argv = sys.argv[1:]
    if not argv:
        print(__doc__)
        return 2
    script = os.path.abspath(os.path.join(ROOT, argv[0]))
    rest = argv[1:]
    assert os.path.isfile(script), script
    shim = make_shim()
    with io.open(script, encoding='utf-8', newline='') as f:
        src = f.read()
    cut = src.rfind('sys.exit(main())')
    assert cut > 0, '入口锚点没找到: %s' % script
    src = src[:cut]
    ns = {'__name__': '__gate__', '__file__': script, '__builtins__': __builtins__}
    old = sys.argv
    sys.argv = [script] + rest
    try:
        exec(compile(src, script, 'exec'), ns)
    finally:
        sys.argv = old
    ab = ns['ab']
    ab.SHIM = shim
    outd = os.path.join(HERE, '_gate', os.path.basename(script).replace('.py', ''))
    os.makedirs(outd, exist_ok=True)
    ns['OUTD'] = outd
    ab.CASE = os.path.join(outd, '_case_%d.txt' % os.getpid())
    print('  [run_gate] %s  shim=%s  OUTD=%s' % (os.path.basename(script),
                                                 os.path.basename(shim), outd))
    return ns['main']()


if __name__ == '__main__':
    raise SystemExit(main())
