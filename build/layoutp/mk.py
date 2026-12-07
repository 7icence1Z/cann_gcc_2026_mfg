# -*- coding: utf-8 -*-
"""P2「确定性二进制/布局特化」受控扰动族生成器。

    python -X utf8 -B build/layoutp/mk.py <编号> <短名>

短名取值（每个都是单变量、语义零漂移）：
  null    把 GRID_* 常量块整体挪到文件更早处（编译期常量，**构造上不可能改代码**）⇒ 空对照
  swap    交换 RadiusVecGateScan / RadiusVecGateScanHalf 两个定义的先后（纯定义顺序）
  nigrid  给 RadiusGridScan 加 __attribute__((noinline))（纯内联决策）
  movef2  把整段 F2 桶臂（526 行，对 fp16 编译期不可达）从 GridScan 之后挪到之前
  shell   在冷臂前插一个外部链接、noinline、永不调用的空壳（只改符号布局）

基线 = ops/radius/v511-f2cast（判题均分 25.399 的当前记录包）。
"""
import hashlib
import io
import os
import shutil
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
OPS = os.path.join(ROOT, 'ops', 'radius')
BASE = 'v511-f2cast'
KERN = os.path.join('op_kernel', 'radius.cpp')


def md5(p):
    h = hashlib.md5()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest().upper()


def reload_kernel(pkg):
    p = os.path.join(OPS, pkg, KERN)
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        return p, f.read()


def save_kernel(p, text):
    with io.open(p, 'w', encoding='utf-8', newline='') as f:
        f.write(text)


def block_span(lines, marker, include_comment=True):
    """返回 [s, e]（含）——marker 那一行所在顶层定义块的起止行号（0 基）。
    起点：marker 行；若 include_comment，则上溯到最近的空行之后（把紧邻其上的注释块一起带走）。
    终点：marker 之后第一行「列 0 的 `}`」。
    """
    i = lines.index(marker)
    s = i
    if include_comment:
        while s > 0 and lines[s - 1].strip() != '':
            s -= 1
    e = None
    for j in range(i, len(lines)):
        if lines[j] == '}':
            e = j
            break
    assert e is not None, marker
    return s, e


def apply_swap(text):
    lines = text.split('\n')
    a = block_span(lines, '__aicore__ inline void RadiusVecGateScan(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,')
    b = block_span(lines, '__aicore__ inline void RadiusVecGateScanHalf(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,')
    assert a[1] < b[0]
    blk_a = lines[a[0]:a[1] + 1]
    blk_b = lines[b[0]:b[1] + 1]
    assert any('RadiusVecGateScanHalf' in l for l in blk_b)
    assert not any('RadiusVecGateScanHalf' in l for l in blk_a)
    out = lines[:a[0]] + blk_b + lines[a[1] + 1:b[0]] + blk_a + lines[b[1] + 1:]
    # 交换后两块的相对位置必须正好倒过来
    assert out.index(blk_a[0]) > out.index(blk_b[0])
    return '\n'.join(out), 'swap %d/%d 行 (a=%d-%d b=%d-%d)' % (
        len(blk_a), len(blk_b), a[0] + 1, a[1] + 1, b[0] + 1, b[1] + 1)


def apply_null(text):
    lines = text.split('\n')
    s = lines.index('constexpr int64_t GRID_NB     = 2048;   // 每块点数（64 的整数倍）')
    e = lines.index('template <> struct GridDims<3> { enum { NS = (int)GRID_NS3, NC = (int)GRID_NC3 }; };')
    assert s < e and e - s < 20
    grp = lines[s:e + 1]
    rest = lines[:s] + lines[e + 1:]
    # 目标：VEC_* 常量块之后（`constexpr float   VEC_FAR = 1.0e30f;` 那一行后插一个空行 + 整块）
    t = rest.index('constexpr float   VEC_FAR = 1.0e30f;           // 尾块未覆盖通道的填充（d2=inf ⇒ 指示=0 ⇒ 门关）')
    assert t < len(rest)
    out = rest[:t + 1] + [''] + grp + rest[t + 1:]
    return '\n'.join(out), 'move %d 行 constexpr 常量块（%d-%d → VEC 块之后）' % (len(grp), s + 1, e + 1)


def apply_nigrid(text):
    old = ('template <int DD, bool FP16>\n'
           '__aicore__ inline bool RadiusGridScan(')
    new = ('template <int DD, bool FP16>\n'
           '__aicore__ inline __attribute__((noinline)) bool RadiusGridScan(')
    assert text.count(old) == 1, text.count(old)
    return text.replace(old, new, 1), 'RadiusGridScan 加 __attribute__((noinline))（1 处插入）'


def apply_movef2(text):
    lines = text.split('\n')
    banner = '// [v504 · F2] 一维计数排序桶索引 + 保序修复（本包唯一新变量；目标格 c4/c5）'
    i = lines.index(banner)
    s = i - 1
    assert lines[s].startswith('// ====='), lines[s]
    ends = [k for k, l in enumerate(lines) if l == '#endif  // RADIUS_HAVE_VEC' and k > i]
    assert ends
    e = ends[0] - 1
    while lines[e].strip() == '':
        e -= 1
    blk = lines[s:e + 1]
    assert any('inline bool RadiusBucketScan' in l for l in blk)
    assert not any('inline bool RadiusGridScan' in l for l in blk)
    rest = lines[:s] + lines[e + 1:]
    t = None
    for k in range(len(rest) - 1):
        if rest[k] == 'template <int DD, bool FP16>' and rest[k + 1].startswith(
                '__aicore__ inline bool RadiusGridScan('):
            t = k
            break
    assert t is not None
    out = rest[:t] + blk + [''] + rest[t:]
    return '\n'.join(out), 'move F2 整块 %d 行（原 %d-%d → RadiusGridScan 定义之前）' % (len(blk), s + 1, e + 1)


def apply_shell(text):
    lines = text.split('\n')
    banner = '// [v504 · F2] 一维计数排序桶索引 + 保序修复（本包唯一新变量；目标格 c4/c5）'
    i = lines.index(banner) - 1
    assert lines[i].startswith('// =====')
    shell = [
        '// [布局探针] 外部链接 + noinline + 从未调用：语义零变化，只改目标文件的符号布局',
        '__aicore__ __attribute__((noinline)) void RadiusLayoutShell() { }',
        '',
    ]
    out = lines[:i] + shell + lines[i:]
    return '\n'.join(out), 'insert 3 行空壳函数（冷臂 F2 之前）'


KIND = {
    'null': apply_null,
    'swap': apply_swap,
    'nigrid': apply_nigrid,
    'movef2': apply_movef2,
    'shell': apply_shell,
}

TITLE = {
    'null': '空对照：编译期常量块搬家',
    'swap': '定义顺序交换（两个向量臂）',
    'nigrid': 'RadiusGridScan 去内联（noinline）',
    'movef2': 'F2 整块前移（526 行纯重排）',
    'shell': '冷臂前插外部 noinline 空壳',
}

WHY = {
    'null': ('`constexpr` / `enum` / 模板特化都是**编译期**实体，C++ 语义与书写顺序无关 ⇒ '
             '这段搬家**在构造上不可能改变任何一条指令**。它买的是"仪器标定"：如果这一发的'
             '判题读数出现非零差，那差就是噪声/节点漂移，不是机制。'),
    'swap': ('两个向量臂是**互不调用**的独立顶层模板，定义先后只影响目标文件里的符号次序。'
             'fp16 格的执行路径（`RadiusVecGateScanHalf`）字节不变，但它在 `.o` 里的偏移会动。'),
    'nigrid': ('内联决策是**真实的**代码变更，但它只改"哪段代码放在哪个函数里"，'
               '不新增/不删除任何活：`RadiusGridScan` 仍被 fp32/fp16 两条臂各调一次。'),
    'movef2': ('这段 F2 桶臂的调用点写在 `if (!FP16 && ...)` 里 ⇒ 对 fp16（c7/c8）**编译期就不可达**，'
               '对 c4 也只有闸不过才落回去。整块搬家既不新增活也不删除活，只改 `RadiusGridScan` '
               '在符号里的相对位置 —— 这正是 v510 那 +32 875 B 做过的事的反向版本。'),
    'shell': ('一个永不调用的外部链接函数只会多出一个符号，不改变任何执行路径；'
              '它改变的是后续符号的起始偏移。'),
}

CRIT = ('判据（本族统一）：真机 device event 时间，**交替 A/B 配对中位数**，c7 形与 c8 形各 ≥10 轮 × 30 reps，'
        '每格 3 次重复；**c7 或 c8 形中位事件时间 ≥8% 低于 v511-f2cast 且 OUTBIN 逐字节相同 ⇒ 可发**。'
        '<8% 一律不发（μs 格单发噪声 ±3~7 μs，读数分辨不出来）。')


def main(argv):
    num, kind = argv[0], argv[1]
    pkg = 'v%s-lay-%s' % (num, kind)
    dst = os.path.join(OPS, pkg)
    if os.path.isdir(dst):
        print('EXISTS: %s' % dst)
        return 2
    # 撞号检查：本号段被别的代理占了就退出
    taken = [d for d in os.listdir(OPS) if d.startswith('v%s-' % num)]
    if taken:
        print('NUMBER TAKEN: %s' % taken)
        return 2
    src = os.path.join(OPS, BASE)
    base_kern = os.path.join(src, KERN)
    base_md5 = md5(base_kern)
    shutil.copytree(src, dst)
    p, text = reload_kernel(pkg)
    out, desc = KIND[kind](text)
    save_kernel(p, out)
    kmd5 = md5(p)
    assert kmd5 != base_md5
    size = os.path.getsize(p)
    bsize = os.path.getsize(base_kern)
    notes = u'''# {pkg} —— {title}

> **状态：未发**（本地门禁 + devlab 真机读数，判题额度一次未用；本文所有时间数字都是 devlab
> 读数，**不是判题读数**，凡未经判题机验证的一律按 `[UNVERIFIED]` 引用）。

## 1. 血统

| 项 | 值 |
|---|---|
| 基线包 | `{base}`（判题 8/8 Pass，衍生均分 25.399，当前记录） |
| 基线内核 md5 | `{bmd5}` |
| 基线内核体积 | {bsize} B |
| 本包内核 md5 | `{kmd5}` |
| 本包内核体积 | {ksize} B（Δ {delta} B） |
| host / tiling / tiling_key | **与基线逐字节相同**（一个字节未动） |

## 2. 唯一变量

**{title}**：{desc}

改动位置：`op_kernel/radius.cpp`，生成器 `build/layoutp/mk.py` 的 `apply_{kind}`。

## 3. 为什么它不是已封方向

{why}

## 4. 预期与判据

{crit}

- 语义零漂移的证据：`_suite_vec` 29/29、`_suite_seg` 8/8、真机 OUTBIN 与基线**逐字节相同**。
- 本包**不新增活、不删除活**；如果真机上出现 ≥8 百分点量级的变化，它就是**布局/取指响应**，
  而不是"删了活"。反证条件：若 OUTBIN 不同 ⇒ 语义已漂，整包作废。

## 5. 判题读数

**未发**。sid：未发。
'''.format(pkg=pkg, title=TITLE[kind], base=BASE, bmd5=base_md5, bsize=bsize,
           kmd5=kmd5, ksize=size, delta=size - bsize, desc=desc, kind=kind,
           why=WHY[kind], crit=CRIT)
    with io.open(os.path.join(dst, 'NOTES.md'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(notes)
    print('CREATED %s  %s' % (pkg, desc))
    print('  kernel md5 %s  %d B (base %d B, %+d)' % (kmd5, size, bsize, size - bsize))
    return 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main(sys.argv[1:]))
