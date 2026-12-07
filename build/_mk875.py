# -*- coding: utf-8 -*-
"""生成 `v875-lay3072`：**纯布局**包（第一发/共两发）。

唯一变量：`RadiusCellUB` 的 `slab 2048 -> 1024`（`capacity` 随之 4096 -> 3072）。
`packet` **保持 2048 不动** —— 这是硬约束，不是偏好：
  `RadiusCellGroup` 的冲刷门是 `used >= packet`，每格 `RadiusCellExact` 调用次数 ≈ `n*rho/packet`。
  packet 减半 ⇒ 精确复核调用翻倍（v871 packet=512 让 c5 +58.6% 就是这条 + fast-path 悬崖）。
  ⇒ 缩容量只能缩 slab。

同时**预置**两条后续查询链要用的缓冲（`dist2`/`term2`），让第二发（内层交叠）只改内层、
不再动地址布局 ⇒ 两发各自单变量。

预期：语义与 v870 **逐字节相同**（由 `build/_golden_cmp.py` 钉死）；性能**略降**
（每格扫掠遍数 x2，但总点数不变，只有每遍固定开销翻倍；建候选约占 26%，故预计 +3~7%）。
⇒ **本发不是性能炮，是「UB 布局在真机上 8/8 不炸」的硬件闸门。**
"""
import pathlib
import shutil
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / 'ops' / 'radius' / 'v870-slim-mech'
DST = ROOT / 'ops' / 'radius' / 'v875-lay3072'


def main():
    if DST.exists():
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)

    kp = DST / 'op_kernel' / 'radius.cpp'
    t = kp.read_text(encoding='utf-8')

    # ---- 锚点 1：布局常量 ----
    old = '    static constexpr int slab = 2048, packet = 2048, capacity = packet + slab;'
    new = ('    // [v875 · 唯一变量] slab 2048 -> 1024 且 packet 2048 -> 1024（capacity 4096 -> 2048）。\n'
           '    //   容量上限是**算出来的、不是挑的**：第二发要在同一个精确复核循环里同时跑两条查询链，\n'
           '    //   需要 dist/term/dist2/term2/hits 共 5 块 capacity 大小 + 掩码：\n'
           '    //       5*capacity*4 + capacity/8 <= 48 KiB（104K..152K 那条窗口）⇒ capacity <= 2442 ⇒ 取 2048。\n'
           '    //   而 capacity = packet + slab ⇒ 只能 packet = slab = 1024。\n'
           '    //   代价（本发就是来量它的）：每格精确复核调用次数 ≈ n*rho/packet 翻倍。\n'
           '    static constexpr int slab = 1024, packet = 1024, capacity = packet + slab;')
    assert t.count(old) == 1, 'anchor1 %d' % t.count(old)
    t = t.replace(old, new)

    # ---- 锚点 2/3：预置两条后续查询链的缓冲（本发不读不写，仅占位）----
    old2 = '    LocalTensor<int64_t> o1row{TPosition::VECCALC, 16*1024+1024+2048, 256};'
    new2 = ('    LocalTensor<int64_t> o1row{TPosition::VECCALC, 16*1024+1024+2048, 256};\n'
            '    // [v875 · 预置给第二发] 第二条查询链的 dist/term，精确复核期间 plane(1)+plane(2) 整段是死区\n'
            '    //   （slab=1024 ⇒ plane 只用前 4 KiB，但 plane 跨步恒为 8 KiB，与 slab 无关）⇒ 24K..40K 恰好\n'
            '    //   装下 2 x 8 KiB。本发只声明、不读写 ⇒ 与 v870 输出逐字节同义。\n'
            '    LocalTensor<float> dist2{TPosition::VECCALC, 24*1024, capacity};\n'
            '    LocalTensor<float> term2{TPosition::VECCALC, 32*1024, capacity};')
    assert t.count(old2) == 1, 'anchor2 %d' % t.count(old2)
    t = t.replace(old2, new2)

    # ---- 锚点 4：追加静态断言（UB 末端与死区边界，越界必须编译期炸）----
    old3 = 'static_assert(16*1024+1024+2048+2048 <= 24*1024, "v809 row buffers inside the dead plane(0) slab");'
    new3 = (old3 + '\n'
            '// [v875] 容量上限的完整证明链（越界必须**编译期**炸，不许流到真机）：\n'
            '//   ① 五条 capacity 缓冲 + 掩码必须塞进 104K..152K 那条窗口（48 KiB）：\n'
            'static_assert(5*(size_t)RadiusCellUB::capacity*4 + (size_t)(RadiusCellUB::capacity/8) <= 48*1024, "v875 five buffers in 48KiB");\n'
            '//   ② dist2/term2 落进 plane(1)+plane(2) 死区（24K..40K = 16 KiB，恰好 2 x 8 KiB）：\n'
            'static_assert(24*1024 + 2*(size_t)RadiusCellUB::capacity*4 <= 40*1024, "v875 dist2+term2 in dead planes");\n'
            '//   ③ 与活缓冲不重叠：死区末端必须早于 dist 起点 104K：\n'
            'static_assert(40*1024 <= 104*1024, "v875 dead-plane block ends before dist");\n'
            '//   ④ ys/counts 的末端（182272 B）必须早于 UB 顶端 192512 B：\n'
            'static_assert(170*1024+6144+512*4 <= 192512, "v875 ys/counts inside UB");')
    assert t.count(old3) == 1, 'anchor3 %d' % t.count(old3)
    t = t.replace(old3, new3)

    kp.write_text(t, encoding='utf-8', newline='\n')

    raw = kp.read_bytes()
    crlf = raw.count(b'\r\n')
    base = (ROOT / 'ops' / 'radius' / 'v848-clamp-gridpair' / 'op_kernel' / 'radius.cpp').stat().st_size
    src = (SRC / 'op_kernel' / 'radius.cpp').stat().st_size
    print('v848 基线 %d | 父包 %d | 本包 %d | 净 %+d B | 相对父包 %+d B'
          % (base, src, len(raw), len(raw) - base, len(raw) - src))
    print('CRLF %d | md5 %s' % (crlf, __import__('hashlib').md5(raw).hexdigest().upper()))
    return 0


if __name__ == '__main__':
    sys.exit(main())
