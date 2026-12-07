# -*- coding: utf-8 -*-
"""在 FACTS.md 末尾追加 §16.10，更正 §16.2 把"待测分解式"当成"已测账"的写法。
只追加，不改既有行。防重复：已存在 '### 16.10' 就退出。
"""
import io
import sys

P = 'FACTS.md'

SEC = """
### 16.10 ⚠️ 自我更正：§16.2 的 `78·P_L + 310·P_C` 是**待测分解式**，不是已测账

§16.2 引用的 `355.797 = 78·P_L + 310·P_C` **不是一个已经测出来的恒等式**，而是 [`build/probe-residual/REPORT.md`](build/probe-residual/REPORT.md) L280 那套**探针设计**里的待解方程：

- `P_L` = 「装载桶」的单价，由探针 **`v990-probe-cellload2x`** 反解（把 `RadiusCellLoad` 幂等再跑一遍，+60 个 op：+20 `DataCopy` / +40 `Gather`；`P_L = Δµs × 1800 / 60`）。
- `P_C` = 「盒距离桶」的边际单价，由探针 **`v991-probe-cellbar2x`** 反解（盒距离桶 + `Adds` + `CompareScalar` 再跑一遍，+220 个 op；`P_C = Δµs × 1800 / 220`）。
- 两个探针**都已建好、都未发** ⇒ **`P_L` / `P_C` 至今是未知量**，残差 `R = 355.797 − 78·Δ₉₉₀/60 − 310·Δ₉₉₁/220` 从未被算出来过。
- 常数口径：`78` = 装载类 op 数；`310 = 220(盒距离) + 66 + 24`（`REPORT.md` L280 原文）。

**§16.2 里唯一带实测读数的部分**是「220 个盒距离桶按 `v839` 的 371 cycle/op 定价 ≈ 45 µs」——这一条成立；**由它反推的 `1848 cycle/op` 才是推论，不是读数。** 引用 §16.2 时按这个粒度引，别把后者当前者。

**顺带记一条判读口径**（同样来自 `probe-residual` §13 那张表，未执行）：
- `v990` 读出 `Δ₉₉₀ ∈ [22, 60] µs`（c4 607~645）⇒ `P_L ∈ [660, 1800] cycle` = **装载里有一半是延迟**，此时先看 `P_C`：若 `P_C` 也远高于 roofline，先发 `v992` 再谈。
- `P_C ≤ 400 cycle` ⇒ 算术在地板上 ⇒ 355.8 的大头必然在装载（H1 方向）；`P_C ≈ 1280~1650` ⇒ 「355.8 = 388 op × 单价」这个加和模型成立（H2 方向）。
- `P_L` 本身被污染：它混了 `PipeBarrier<PIPE_ALL>` 与两次 `Gather`（放大器是整段复制）⇒ **`P_L` 不是纯 DMA 价**，报账时必须写明。

⇒ **16.3 说 H1 是"唯一活着的假说"要降级为"唯一没被静态排除的假说"**：H2 只能由 `v990`/`v991`/`msobjdump -d`（16.8）来判，不能由静态清点判。
"""


def main():
    txt = io.open(P, encoding='utf-8', newline='').read()
    assert '\r' not in txt, 'FACTS.md 已有 CR'
    n_before = len([x for x in txt.split('\n') if x.strip()])
    if '### 16.10' in txt:
        print('SKIP: 已存在 ### 16.10')
        return 2
    if '## §16' not in txt:
        print('ABORT: 找不到 ## §16 锚点')
        return 1
    add = '' if txt.endswith('\n') else '\n'
    out = txt + add + SEC
    assert out.startswith(txt), '前缀被改动'
    assert '\r' not in out
    bad = [c for c in out if ord(c) < 0x20 and c not in '\n\t']
    assert not bad, '有控制字符'
    io.open(P, 'w', encoding='utf-8', newline='').write(out)
    re_txt = io.open(P, encoding='utf-8', newline='').read()
    print('bytes=%d lines=%d segtitles=%d CR=%d ctrl=%d 16.10x%d'
          % (len(re_txt.encode()), len(re_txt.split('\n')),
             len([x for x in re_txt.split('\n') if x.strip()]),
             re_txt.count('\r'),
             len([c for c in re_txt if ord(c) < 0x20 and c not in '\n\t']),
             re_txt.count('### 16.10')))
    print('prefix_unchanged=%s' % re_txt.startswith(txt))
    return 0


if __name__ == '__main__':
    sys.exit(main())
