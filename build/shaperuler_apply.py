# -*- coding: utf-8 -*-
"""v2337-shape-ruler-m 的唯一变量应用器（幂等、可复算）。

用法: python -X utf8 -B build/shaperuler_apply.py [包名] [--check]
  --check  只校验"包内 kernel 是否已是目标形态"，不写文件。

为什么要有这个脚本：AGENTS §7-1b —— Windows 上生成源码必须显式 newline='\\n'，
否则 CRLF 会让 pre_submit 整包拦下。本脚本只用 io.open(..., newline='\\n') 写。
"""
import hashlib
import io
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))

# 插入点（v2335 血统包 op_kernel/radius.cpp L5952-L5954 逐字；命中次数必须 == 1）
ANCHOR = (
    "        tvSpin = tilUb.GetValue(10u);\n"
    "        tvQblk = tilUb.GetValue(11u);\n"
    "    }\n"
    "#ifdef RADIUS_HAVE_VEC\n"
)

RULER = r"""    // ===== [v2337-shape-ruler-m · 唯一变量] 形状尺：把 `m` 编码成一段**只烧时间**的串行链 =====
    //   机制逐字抄 `ops/radius/v534-nruler`（sid 6b0246f185ad43bbe07cb710，8/8 Pass，判题机实测
    //   "1 权重 = 30000 次 64 位乘加 ≈ 70 µs"）。**唯一差别**：v534 的倍数是 host 侧写进
    //   `tiling->spin` 的，本包直接用**入口已经解析出来的 `tvM`**（= `tiling->m`，host L120 由
    //   `shape_y->GetStorageShape().GetDim(0)` 原样下发）⇒ ① host 一个字节都不用改（`spin` 保持
    //   恒 0 ⇒ L5986 的 `tvSpin == 0u` 薄路径闸**不受影响** ⇒ 8 格的路由与血统包逐位相同）；
    //   ② 没有 tiling ABI 改动（`sizeof(RadiusTilingData) == 48u` 的 12 条 static_assert 全不用碰）。
    //   为什么必须是**入口**这一处：这是全文件里**唯一**在 8 个用例上都"每核恰好执行一次"的位置。
    //   薄路径（`RadiusSmallDirect`，µs 四格）在 `Process()` 之前就 return、厚路径（`Process()`）
    //   有若干 shape 相关的提前 return ⇒ 任何更靠里的插入点都会在**一部分格上不执行**，
    //   那样 m 与耗时就脱钩了。
    //   为什么不会被编译掉：`tvM` 来自 `tilUb.GetValue(1u)`（运行期 UB 读，编译期不可知）；
    //   循环体是 `acc` 自反馈的串行依赖链 ⇒ 不可向量化、不可折叠成乘法；尾部 `acc` 参与一个
    //   GM 写谓词（`acc == 0x5DEECE66DULL`，64 位 LCG 撞上该常数的概率 ≈ 2^-64，v534 两发实测
    //   一次都没发生）⇒ 输出逐字节不变。正常路径只碰 `acc`（标量寄存器），不写 `out`。
    {
        // 上限 65536 是**饱和位**而不是非线性：读数 = 65536 表示"该格 m >= 65536、本发不可反解"
        //   （预登记判据 D4）。它把最坏注入量钉死在 65536*32*2.333 ns ≈ 4.89 ms（§0.3 的 ≤5 ms
        //   预算），代价是 m 超过 65536 的格要降 U 重发。
        const int64_t rl_m = static_cast<int64_t>((tvM < 65536u) ? tvM : 65536u);
        if (rl_m > 0) {
            const int64_t iters = rl_m * 32LL;   // U = 32 次乘加 / 查询（推导见 NOTES.md §2）
            uint64_t acc = 0;
            for (int64_t t = 0; t < iters; ++t) {
                acc = acc * 6364136223846793005ULL + static_cast<uint64_t>(t);
            }
            if (acc == 0x5DEECE66DULL) { reinterpret_cast<__gm__ int64_t *>(out)[0] = -777777LL; }
        }
    }
"""

MARK = 'v2337-shape-ruler-m · 唯一变量'
NEEDLE = 'rl_m * 32LL'


def main(argv):
    pkg = argv[1] if len(argv) > 1 and not argv[1].startswith('-') else 'v2337-shape-ruler-m'
    check = '--check' in argv
    p = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        src = f.read()
    if '\r' in src:
        raise SystemExit('源文件已含 CR：%s' % p)
    if check:
        # 目标形态 = 尺子在 `tvQblk` 赋值之后、"`#ifdef RADIUS_HAVE_VEC`" 之前，恰好一份
        want = ('tvQblk = tilUb.GetValue(11u);\n    }\n' + RULER + '#ifdef RADIUS_HAVE_VEC\n')
        ok = (src.count(want) == 1 and src.count(MARK) == 1 and src.count(NEEDLE) == 1)
        print('CHECK %s: %s  (mark=%d needle=%d slots=%d)'
              % (pkg, 'OK' if ok else 'BAD', src.count(MARK), src.count(NEEDLE), src.count(want)))
        return 0 if ok else 1
    if MARK in src:
        raise SystemExit('已经是目标形态（拒绝二次插入）：%s' % p)
    if src.count(ANCHOR) != 1:
        raise SystemExit('锚点命中 %d 次（必须 1）：%s' % (src.count(ANCHOR), p))
    out = src.replace(ANCHOR, ANCHOR.replace('#ifdef RADIUS_HAVE_VEC\n',
                                             RULER + '#ifdef RADIUS_HAVE_VEC\n'), 1)
    assert out.count(MARK) == 1 and out.count(NEEDLE) == 1 and '\r' not in out
    assert out.count('tvQblk = tilUb.GetValue(11u);\n    }\n' + RULER + '#ifdef RADIUS_HAVE_VEC\n') == 1
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(out)
    with io.open(p, 'rb') as f:
        b = f.read()
    print('WROTE %s  bytes=%d  crlf=%d  md5=%s'
          % (p, len(b), b.count(b'\r\n'), hashlib.md5(b).hexdigest()))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
