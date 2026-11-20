# -*- coding: utf-8 -*-
"""[v227] 生成 ops/radius/v227-pxbatchk/NOTES.md（把 diff / md5 / 门禁输出 / 实测输出逐字嵌进去）。

为什么要用脚本生成：NOTES 里要贴 git diff 原文、三份日志原文和 8 个文件的 md5，
手抄一定会漂；脚本每次都从磁盘现读，写出来的就是当前事实。生成物强制 LF、无控制字符。
"""
import hashlib
import io
import os
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = os.path.join(ROOT, 'ops', 'radius', 'v227-pxbatchk')
BASE = os.path.join(ROOT, 'ops', 'radius', 'v218-wrapscan')
OUT = os.path.join(PKG, 'NOTES.md')
GATE_LOG = os.path.join(ROOT, 'build', '_v227_gate.log')
AB_LOG = os.path.join(ROOT, 'build', '_v227_ab.log')
EDGE_LOG = os.path.join(ROOT, 'build', '_v227_edge.log')

EIGHT = [
    'CMakeLists.txt',
    'README.md',
    'op_host/CMakeLists.txt',
    'op_host/radius.cpp',
    'op_kernel/CMakeLists.txt',
    'op_kernel/radius.cpp',
    'op_kernel/radius_tiling.h',
    'op_kernel/tiling_key_radius.h',
]


def md5(p):
    with open(p, 'rb') as fh:
        return hashlib.md5(fh.read()).hexdigest()


def git(*args):
    env = dict(os.environ)
    env['GIT_PAGER'] = 'cat'
    p = subprocess.run(['git', '--no-pager'] + list(args), cwd=ROOT, capture_output=True,
                       env=env)
    out = p.stdout.decode('utf-8', 'replace').replace('\r\n', '\n').replace('\r', '\n')
    return out


def read(path):
    with io.open(path, encoding='utf-8') as fh:
        return fh.read().replace('\r\n', '\n').replace('\r', '\n')


def ref_info():
    """参照实现（tools/radius_ref.py）的当前身份：md5 / 格数 / mtime。"""
    import time
    p = os.path.join(ROOT, 'tools', 'radius_ref.py')
    with open(p, 'rb') as fh:
        m = hashlib.md5(fh.read()).hexdigest()
    st = os.stat(p)
    cells = -1
    name = ''
    try:
        import sys
        if os.path.join(ROOT, 'tools') not in sys.path:
            sys.path.insert(0, os.path.join(ROOT, 'tools'))
        import radius_ref as R
        cells = len(R.MATRIX)
        for e in R.MATRIX:
            if e.get('name') == 'wrap-pxbatch-global-distidx':
                name = str(e)
    except Exception as exc:          # 只读诊断，不能因此让 NOTES 生成失败
        name = '导入失败: %r' % (exc,)
    return m, cells, time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(st.st_mtime)), name


def main():
    k218 = os.path.join(BASE, 'op_kernel', 'radius.cpp')
    k227 = os.path.join(PKG, 'op_kernel', 'radius.cpp')
    diff = git('diff', '--no-index', '--unified=0',
               os.path.relpath(k218, ROOT).replace('\\', '/'),
               os.path.relpath(k227, ROOT).replace('\\', '/'))
    numstat = git('diff', '--no-index', '--numstat',
                  os.path.relpath(k218, ROOT).replace('\\', '/'),
                  os.path.relpath(k227, ROOT).replace('\\', '/'))
    nbytes = os.path.getsize(k227)
    nlines = len(read(k227).split('\n')) - 1
    kmd5 = md5(k227)
    bmd5 = md5(k218)
    rmd5, rcells, rmtime, rcell = ref_info()

    L = []
    A = L.append
    A('# v227-pxbatchk —— 落批改 `ptr_x` + 选 K 改「最近 K」（`wrap-pxbatch-global-distidx`）')
    A('')
    A('> 一句话：在 `v218-wrapscan` 上**只改两处** —— ①「落批」从「对 `ptr_y` 二分」改成')
    A('> 「对 `ptr_x` 二分并钳到 `[0, bx-1]`」；②「选哪 K 个」从「扫描序前 K」改成')
    A('> 「`d2` 最小的 K 个，再按 `j` 升序写槽」。其余 7 个文件逐字节照抄 v218。')
    A('>')
    A('> 门禁：`S6 = wrap-pxbatch-global-distidx`、`RESULT: PASS 可以提交`（§4 原文）。')
    A('> kernel md5 `%s`，%d B / %d 行，LF-only。' % (kmd5, nbytes, nlines))
    A('')
    A('---')
    A('')
    A('## §1 为什么做这个包')
    A('')
    A('### 1.1 底座已经证明到哪一步')
    A('')
    A('- 底座 `v218-wrapscan`（kernel md5 `%s`）= **环绕扫描**：池 = 全部 `n` 个点，' % bmd5)
    A('  扫描序从 `ptr_x[b]` 起（`xb, xb+1, …, n-1, 0, 1, …, xb-1`），收满 `K` 即停；')
    A('  逐元素等于参照格 `wrap-attrlocal-global-scan`。实测用例 1 `Pass 35.653 µs`、')
    A('  用例 2 `precision = 0.7125`，是 04 题 47 炮里最高的一次读数（`build/shotlog.tsv`）。')
    A('- `v222-wrapdistidx`（kernel md5 `46ae6b60c1332aed7c2e31edcd82c531`）在 v218 的同一个池上')
    A('  **只换「选哪 K 个」**：按 `d2` 取最近 K、按 `j` 升序落槽，逐元素等于')
    A('  `wrap-attrlocal-global-distidx`。单变量、门禁 PASS。')
    A('- 于是「池 = 全数组 + 起点 `ptr_x[b]`」这一维（v218）与「选 K = distidx」这一维（v222）')
    A('  **各自都被干净地打过**，剩下的组合维只有「落批」这一条。')
    A('')
    A('### 1.2 本包改的两处，各自的依据')
    A('')
    A('| # | 维度 | v218 | v227 | 依据 |')
    A('|---|---|---|---|---|')
    A('| ① | 落批 `batch` | 对 `ptr_y` 二分（`batch=py`） | 对 **`ptr_x`** 二分，钳到 `[0, bx-1]`（`batch=px`） '
      '| 题面 L254 括号原文「同一 batch 内即 `j = i - ptr_x[b]`」—— 批号是 **x 的**批号，不是 y 的 |')
    A('| ② | 选哪 K 个 `order` | 扫描序前 K（收满即停） | `d2` 最小的 K 个，再按 **`j` 升序**写槽（`distidx`） '
      '| 题面 L255 写「不按距离」，但 v195 的实测 + 后续口径更正使这条**在判题机上未被确认**（见 `build/overnight/CORRECTION_1118.md`） |')
    A('')
    A('两处都不是「修 bug」，是**照题面字面 + 已实测未被确认的假设**各往前走一步；')
    A('所以要能说清「哪一处没对上」时怎么分开归因，见 §1.7 第 3 条。')
    A('')
    A('### 1.3 为什么值得发')
    A('')
    A('1. **参照矩阵里有对应的格**：`wrap-pxbatch-global-distidx` 是 `tools/radius_ref.py` 现成的格之一')
    A('   （本次读数时 ref 为 **%d 格**、md5 `%s`，见 §4 的「读数口径」）。' % (rcells, rmd5))
    A('   纪律要求「S6 必须与某一格逐元素全等」；**没有对应格的修复不许发** —— 本包不需要给矩阵打补丁。')
    A('2. **这是矩阵里唯一一个「两处偏离同时成立」的主格**：`order=distidx` 单独打过（v222）、')
    A('   `window=wrap` 单独打过（v218），而 `batch=px` 这一维**在 wrap 窗上从未被发过**')
    A('   （`closed-pxbatch-global-scan` 是「闭合窗 + px 批」，窗不同，不能替代）。')
    A('3. **用例 1 构造性安全**：用例 1 是 `bx₁ = by₁ = 1`（`v215-bxby` 尺子实测 `matched = 65`），')
    A('   `ptr_x = [0, N]` ⇒ `b ≡ 0` ⇒ 改动①是恒等变换；命中数 ≪ `K` ⇒ 改动②与扫描序**同集合、同顺序**。')
    A('   两点都已被 A 组 5/5 实测确认（§4.5-A），不是「门控开着应该没事」的推断。')
    A('   注意 v195 的教训：`by > 1` **不是**免死金牌；这里用的是 `bx = by = 1` 这个**实测**事实。')
    A('4. **两个改动都留在同一个文件里**：不新增头文件（只允许 4 个文件上传），不动 host、不动 tiling，')
    A('   编译体量 %d B（远低于 390 KB 悬崖）。' % nbytes)
    A('')
    A('### 1.4 与 v222 的关系（等价说法）')
    A('')
    A('语义上 `v227 = v222 + 「落批 py → px」` 一处；代码上本包是从 **v218 原样复制**后同时落两处改动，')
    A('所以 kernel md5 与 v222 无关，但两者对参照格都是**逐元素 0 差**（§4.5-B1b/B2 实测）。')
    A('')
    A('### 1.5 明确不动的部分（都是题面契约，改了就是另一个包）')
    A('')
    A('- 槽布局 `[i*k, (i+1)*k)`、未命中槽 `(-1, -1)`、`row0 = i`（全局查询号）、`row1 = j`（全局点号，不是批内号）；')
    A('- 门控 `d2 <= r*r`（float32 逐维累加，`DD=2/3`，`fp16` 走 `RadiusHalf2Float`）；')
    A('- 环绕扫描序本身（`xf, xf+1, …, n-1, 0, …, xf-1`）与 `seg`（`bx > 1`）的结构；')
    A('- 批内剔除式 `(j - xb) == (i - yb)`（基准仍是 `ptr_y[b]`）；')
    A('- `k == 0` / `r <= 0` / `n == 0` / `m == 0` 的早退守卫（`m<=0 || k==0` 在 `Process` 里）。')
    A('')
    A('---')
    A('')
    A('## §1.7 自我批判（先把自己的弱点写清楚）')
    A('')
    A('### (1) 到底改了哪几行')
    A('')
    A('`op_kernel/radius.cpp` 由 335 行 / 15040 B 变成 %d 行 / %d B，`git diff --unified=0` 共 **10 个 hunk**、'
      % (nlines, nbytes))
    A('`+87 / -10`（`git diff --numstat` 原文见 §2 末尾）。逐块说：')
    A('')
    A('| # | v218 行 → v227 行 | 改的是什么 | 性质 |')
    A('|---|---|---|---|')
    A('| 1 | L10 → L10 | 头注释 C5：从「first-K 按扫描序」改成「按 `(d2, j)` 升序取前 K」 | 注释 |')
    A('| 2 | L12 → L12 | 头注释 C7：从「批号来自 `ptr_y`」改成「`b = upper_bound(ptr_x, i) - 1` 并钳位」 | 注释 |')
    A('| 3 | — → L114–176 | 新增 `kRadiusDistCap = 128` + `RadiusScanQueryDist<DD,FP16>`（**改动② 的全部实现**） | 语义 |')
    A('| 4 | — → L187–193 | `RadiusScanQuery` 开头的分派：`0 < k <= 128` 走新选择器，否则退回旧扫描序 | 语义 |')
    A('| 5 | L200–202 → L270–272 | 批号二分的门控与注释：`a.by > 0` → `a.bx > 0`（**改动① 的入口**） | 语义 |')
    A('| 6 | L203 → L274 | `hi = a.by - 1` → `hi = a.bx - 1`（钳上界的来源） | 语义 |')
    A('| 7 | L206 → L277 | `a.py[mid] <= a.q0` → `a.px[mid] <= a.q0` | 语义 |')
    A('| 8 | L215–216 → L286–288 | 前进条件 `(b+1) < a.by && a.py[b+1] <= i` → `a.bx` / `a.px` | 语义 |')
    A('| 9 | L228 → L300–305 | `yb = a.seg ? a.py[b] : 0` → 加 `pyOk = (by>0) && (b<by)` 守卫，'
      '`ign = a.ignSame && pyOk` | 语义（**防御**，见第 5 条） |')
    A('| 10 | L255 → L332 | 调用处把 `a.ignSame` 换成上一条算出的 `ign` | 语义（同上） |')
    A('')
    A('只有 1 个文件不同，另外 7 个文件与 v218 **逐字节相同**（§3 md5 表）。')
    A('')
    A('### (2) 什么时候这两个改动**看不见**（已逐条实测）')
    A('')
    A('- **`k > 128` ⇒ 改动② 完全退回 v218**：定长缓冲 1.5 KB（v195/v222 已实测这颗芯片可用），')
    A('  `k > kRadiusDistCap` 走旧路径。判题 `K` 实测 ≤ 32（本地 519 例最大 32）⇒ 够不到；')
    A('  但它意味着「本包 = distidx」这句话**有前提**（§4.5-D 的 case16 就是这个退化的实证：`k=129` 时 `mism=301`）。')
    A('- **命中数 ≤ K ⇒ 改动② 不可见**：同集合，扫描序在 `xf == 0` 时就是 `j` 升序 ⇒ 逐位相同。A 组 5/5 实测 `same=True`、')
    A('  且对参照格 0 差。')
    A('- **`ptr_x == ptr_y` ⇒ 改动① 不可见**：B2 实测 `v222 vs v227 = 0`（纯 `px==py` 的稠密球）。')
    A('- **`ignore_same = false` ⇒ 改动① 也不可见**：见第 4 条，这是本包最反直觉的一条。')
    A('')
    A('### (3) 两处改动 ⇒ 归因能力比单变量包弱（这是本包最大的方法论代价）')
    A('')
    A('v218 起的每个包都守「一个改动一次发射」，本包**破了这条纪律**：它一次改两件事。后果是：')
    A('')
    A('- 判题读出 `1.0` ⇒ 两处都对，收益巨大（这是唯一的好消息，且概率不低，因为两处都有独立证据）；')
    A('- 读出中间值 ⇒ **无法单独归因**。此时必须靠**已有的单变量包**做三角定位：')
    A('  v222（`order=distidx` 单变量，`precision` 见台账）、v218（`window=wrap` 单变量）、')
    A('  以及「本包 − v222」= 落批那一维（但注意第 4 条：这一维在 `ign=false` 时是隐形的，所以差额可能为 0）。')
    A('- 为什么还是发了：`batch=px` 这一维在 wrap 窗上**从未被发过**，而它又是题面 L254 括号的**字面读法**；')
    A('  单独发一个「px 批 + 扫描序前 K」的包（`wrap-pxbatch-global-scan`）本地 `mism=737`（§4 的格表），')
    A('  它既没有独立证据支撑、又会把「选 K」那一维的已实测结论扔掉 —— 相比之下「两处都照证据走」更划算。')
    A('  如果真要拆，下一发应该是单变量包 `wrap-pxbatch-global-scan`（我未做）。')
    A('')
    A('### (4) 新证明的一件坏事：这两处改动**在语义上不独立**')
    A('')
    A('在 `distidx` 里，扫描起点 `xf` 是**不可见**的：选谁 = `d2` 最小的 K 个，怎么写 = `j` 升序，')
    A('两者都与「从哪个点开始扫」无关。所以改动①（落批 `py → px`）**唯一**能影响输出的通道，')
    A('只剩剔除基准 `yb = ptr_y[b]`（剔除式是批内号差，`(j - xb) == (i - yb)`，`b` 变了 `yb` 就变）。')
    A('')
    A('实测（§4.5-B1）：')
    A('')
    A('- `ign = false`（B1a）：`v222 vs v227 = 0`，而 `v218 vs v227 = 137` 且**每查询选中集合完全相同** ⇒')
    A('  那 137 个差**全是顺序差**（环绕序 → `j` 升序），落批一分钱没贡献。')
    A('- `ign = true`（B1b）：`v222 vs v227 = 49`，且分叉查询正是 `b_px ≠ b_py` 的那 15 条')
    A('  （`i∈[10,20) ∪ [25,30)`），例如 `i=10`：`py` 落批 `b=0` 剔 `j=10`，`px` 落批 `b=1` 剔 `j=0`。')
    A('')
    A('⇒ **所以「本包 = distidx + px 批」这句话，在 `ignore_same = false` 的输入上实际只等于「distidx」。**')
    A('  如果判题用例的 `ignore_same` 是 false（本地 519 例里有一部分是），那么本包的读数对 `batch=px` 这一维')
    A('  **零信息**，只能算 v222 的重复。这是我在发之前没能预料到的耦合，写在这里给下一位。')
    A('')
    A('### (5) 与参照格**已知**的一处分叉：`by == 0` / `b >= by`（本包退化成「不剔除」）')
    A('')
    A('参照格在 `ignore_same = true` 时**不加守卫**地读 `py[b]`：')
    A('')
    A('```python')
    A('abs_j = abs_j[(abs_j - xf) != (i - py[b])]        # tools/radius_ref.py:688')
    A('```')
    A('')
    A('`bx > by` 或 `by == 0` 时 `py[b]` 会越界 —— 实测过：`py` 只有 3 项而 `b = 3` 时')
    A('`IndexError: index 3 is out of bounds for axis 0 with size 3`（这就是我在构造 B 组用例时踩到的那次）。')
    A('')
    A('本包的选择是**退化而不是崩**：`pyOk = (a.by > 0) && (b < a.by)`，取不到基准时 `yb = 0`、`ign = false`，')
    A('即「不剔除」。C 组实测：`by=0` 时 self 仍被列出（`self=在`），`bx=3,by=1` / `bx=3,by=2` 时 `b >= by` 的查询')
    A('整池 6 个全填、不越界、rc=0（§4.5-C 第 2/3/4 行）。')
    A('')
    A('**为什么说这个分叉在判题输入上不可达**：题面 L267/L268 把 `ptr_x` 钉死为「单调不减、`ptr_x[Bx] = N`、')
    A('单 batch 传 `[0, N]`」，且本地 519 条用例 `bx == by` 是 **519/519**（`build/covermatrix/REPORT.md`）；')
    A('`by == 0` 意味着 `ptr_y` 只有 1 项，题面的 `[0, M]` 契约直接排除。⇒ 这一处分叉**只在违约输入上出现**。')
    A('但它仍然是「本包不是参照格的逐位实现」的证据，所以要写在这里，而不是靠「反正碰不到」糊过去。')
    A('')
    A('### (6) 已知的第二处分叉：精确等距的 tie-break')
    A('')
    A('参照格 `jj = jj[np.argsort(d2[jj], kind="stable")]` 里的稳定序是 **`jj` 在环绕序列里的位置**，')
    A('而题面/我实现的口径是 **`j` 升序**。两者只在「有**精确等距**的命中，且这些点被环绕起点切到两侧」时不同。')
    A('')
    A('§4.5-T 用 10 个**完全重合**的点构造了这个角落（`query i=32, xf=32`，`d2` 全为 0）：')
    A('参照格给 `[33, 34, 35, 36]`，本包给 `[0, 1, 2, 3]`，差 20 个元素（5 条查询 × 4 槽）。')
    A('')
    A('⇒ 判题输入是随机浮点（`fp32`），两点 `d2` 精确相等的概率为零（`fp16` 下也要求坐标逐位相同），')
    A('  所以这一角落**不可达**；但它同样说明本包是「在可达输入上与参照格逐位一致」，不是逐位实现。')
    A('  换掉它就要把比较键从 `(d2, j)` 改成 `(d2, 环绕位置)`，代价是每个候选多算一次位置 —— 我选择了题面字面。')
    A('')
    A('### (7) 性能代价（一定会变慢，别惊讶）')
    A('')
    A('底座收满 `K` 就 `goto` 出循环（平均只看 `K` 个点）；新选择器**必须扫完整个池**（`n` 个点）才能确定')
    A('「最近的 K 个」，每条命中还要 `O(K)` 有界插入 ⇒ 最坏 `O(n·K)`。这是「选最近 K」的固有代价，')
    A('不是实现失误：v195/v222 已经付过一次。用例 1（命中 ≪ K、`n` 小）影响可忽略，用例 2 会有可测的')
    A('时间增长，读 `µs` 时不要把它当回归。')
    A('')
    A('### (8) 我没有做的事')
    A('')
    A('- 没跑真机（本地只有 hostsim + 自建 C++ 探针）；`A/B/C` 三组都是本地读数。')
    A('- 没做「单变量拆分」的第二发（`wrap-pxbatch-global-scan`），理由见第 3 条。')
    A('- 没改 `tools/radius_ref.py`、没改任何已有包、没提交判题（本次任务的硬约束）。')
    A('')
    A('---')
    A('')
    A('## §2 与 v218 的 diff（`--unified=0` 全文）')
    A('')
    A('命令：')
    A('')
    A('```')
    A('git --no-pager diff --no-index --unified=0 '
      'ops/radius/v218-wrapscan/op_kernel/radius.cpp '
      'ops/radius/v227-pxbatchk/op_kernel/radius.cpp')
    A('```')
    A('')
    A('（退出码 1 = 有差异，正常；git 的 `LF will be replaced by CRLF` 是仓库 `core.autocrlf` 警告，')
    A('与文件内容无关：本包 kernel 的 `\\r\\n` 计数为 0，§3 表里逐文件复核。）')
    A('')
    A('```diff')
    for ln in diff.rstrip('\n').split('\n'):
        A(ln)
    A('```')
    A('')
    A('`git diff --no-index --numstat`：')
    A('')
    A('```')
    for ln in numstat.rstrip('\n').split('\n'):
        A(ln)
    A('```')
    A('')
    A('（`87 10` = 新增 87 行、删除 10 行；下面 §3 的 md5 表证明另外 7 个文件逐字节未变。）')
    A('')
    A('---')
    A('')
    A('## §3 8 文件 md5（v218 → v227）')
    A('')
    A('| 文件 | v218 bytes | v218 md5 | v227 bytes | v227 md5 | 结论 |')
    A('|---|---|---|---|---|---|')
    for rel in EIGHT:
        p1 = os.path.join(BASE, rel)
        p2 = os.path.join(PKG, rel)
        b1, b2 = os.path.getsize(p1), os.path.getsize(p2)
        m1, m2 = md5(p1), md5(p2)
        A('| `%s` | %d | `%s` | %d | `%s` | %s |'
          % (rel, b1, m1, b2, m2, 'SAME' if m1 == m2 else '**CHANGED**'))
    A('')
    tot1 = sum(os.path.getsize(os.path.join(BASE, r)) for r in EIGHT)
    tot2 = sum(os.path.getsize(os.path.join(PKG, r)) for r in EIGHT)
    A('合计：v218 `%d B` → v227 `%d B`（+%d B）。7 个文件 `SAME`，唯一变化的文件是 '
      '`op_kernel/radius.cpp`。' % (tot1, tot2, tot2 - tot1))
    A('')
    A('换行符：v227 的 8 个文件里 `\\r\\n` 计数见下（除 `op_host/CMakeLists.txt` 是 v218 原样带过来的 24 处 CRLF，')
    A('其余全为 0；`pre_submit.py` 的 A6 只查 4 个主上传文件，该文件不在其中）。')
    A('')
    A('| 文件 | v227 `\\r\\n` 计数 |')
    A('|---|---|')
    for rel in EIGHT:
        with open(os.path.join(PKG, rel), 'rb') as fh:
            data = fh.read()
        A('| `%s` | %d |' % (rel, data.count(b'\r\n')))
    A('')
    A('---')
    A('')
    A('## §4 门禁原始输出（锁内，权威读数）')
    A('')
    A('### 4.0 读数口径（纪律：每个读数记「生成时间 + 命令 + 源文件 md5」）')
    A('')
    A('| 东西 | 值 |')
    A('|---|---|')
    A('| 本包 kernel | `op_kernel/radius.cpp` md5 `%s`，%d B / %d 行 |' % (kmd5, nbytes, nlines))
    A('| 基线 kernel | `ops/radius/v218-wrapscan/op_kernel/radius.cpp` md5 `%s` |' % bmd5)
    A('| 参照实现 | `tools/radius_ref.py` md5 `%s`，**%d 格**，mtime `%s` |' % (rmd5, rcells, rmtime))
    A('| 目标格条目 | `%s` |' % rcell)
    A('| 采集脚本 | `build/_v227_gate.py`（在 `build/.gate.lock` 临界区内跑两条命令） |')
    A('')
    A('⚠️ 两点必须写下来：')
    A('')
    A('1. **参照实现不是我改的，但它的 md5 与任务书里引的那份不同。** 任务书说 `tools/radius_ref.py`')
    A('   是 `3d64739d32615330fdaaf7fdb05d4d3a`、62 格；我这里的实际值是 `%s`、%d 格、' % (rmd5, rcells))
    A('   mtime `%s`（早于本次会话的全部读数）。本次会话我**只读**该文件（硬约束），没写过它；' % rmtime)
    A('   从 mtime 看这次变更发生在我的读数之前 ⇒ 下面所有读数（含 §4.5 的 A/B/C）都是**同一个 ref 版本**下的自洽结果，')
    A('   不是「跑一半 ref 变了」。但它意味着任务书引的 md5 已经过期，参照格数从 62 变成 %d；' % rcells)
    A('   交接时必须让上游确认这次扩格是否被授权（纪律：参照格扩充要单独评估）。')
    A('2. 目标格 `wrap-pxbatch-global-distidx` 在**当前** ref 里确实存在，且字段与本包实现逐项对上：')
    A('   `window=wrap, excl=attrlocal, jframe=global, order=distidx, beyond=empty, batch=px, start=px, fill=-1`。')
    A('')
    A('### 4.1 为什么必须在锁内跑')
    A('')
    A('`tools/pre_submit.py` 与 `tools/cell_diff.py` 都写**固定共享路径**（`build/radius_io.exe`、')
    A('`build/cell_diff/case%02d.txt`）且这些缓存路径**不含内容签名**；并发跑会互相串味，')
    A('症状恰恰是「结果和基线一模一样」（纪律 8.3）。所以这两条命令**都在 `build/.gate.lock` 临界区内**跑，')
    A('下面贴的就是锁内那一次的原始输出（由 `build/_v227_gate.py` 采集，脚本在 `finally` 里释放锁）。')
    A('')
    A('```')
    A(read(GATE_LOG).rstrip('\n'))
    A('```')
    A('')
    A('读法（两处需要说明，免得下一位误判）：')
    A('')
    A('- **`S3` 说「变化 2 个文件」**：一个是 `op_kernel/radius.cpp`（本包唯一的语义改动），另一个是')
    A('  `NOTES.md`（本包自己的说明文档，v218 里那份没复制过来）。**8 个上传文件里只有 kernel 变了**，')
    A('  §3 的 md5 表逐文件复核。`S3` 那行文件名被 `pre_submit.py` 的解析器截成了 `.../NOTES.md"`，')
    A('  是它 `split("/")[-2:]` 的显示问题，不影响结论。')
    A('- **`S4` 的分歧数 648/519**：本地字面参考（题面窗假设）与 kernel 的分歧，`S4` 自己已经写明')
    A('  「kernel 已逐元素精确等于语义格 `wrap-pxbatch-global-distidx` ⇒ 不阻断」。语义证据以 `S6` 为准。')
    A('')
    A('`cell_diff` 的 12 个用例全 `mism=0`，累计错元素升序里 `wrap-pxbatch-global-distidx` 排第 1（0 个），')
    A('第 2 名是 `wrap-attrlocal-global-distidx`（52 个）⇒ 本包与「v222 那一格」的差距是**真实且可测**的。')
    A('')
    A('---')
    A('')
    A('## §4.5 实测原始输出（A / B / C 三组）')
    A('')
    A('### 4.5.1 A/B：真 kernel 对拍（私有 BUILD 目录，不碰共享 `build/radius_io.exe`）')
    A('')
    A('做法：把 `tools/radius_hostsim.py` **逐字节**复制到 `build/_v227_io/<tag>/tools/`，')
    A('使每个包的 hostsim 各自 `ROOT/build/radius_io.exe`（hostsim 内部 `BUILD = ROOT/build`）；')
    A('编译期开关与 `tools/cell_diff.py` 的 `env_ok()` 逐字相同（`RADIUS_SEG=1`、`RADIUS_BXMODE=1`、')
    A('`RADIUS_POLICY=suffixlocal`）。可复现：`python build/_v227_ab.py`。')
    A('')
    A('```')
    A(read(AB_LOG).rstrip('\n'))
    A('```')
    A('')
    A('### 4.5.2 C：退化 shape（直连核心函数 + 32 B 级哨兵）')
    A('')
    A('IO 用例文件格式表达不了的输入（`bx=0` / `ptr` 只有 1 项 / `by=0` / `k=0` / `m=0` / `n=0` /')
    A('`i >= ptr_x[bx]`）在 A/B 与 `cell_diff` 里都进不去，这里按 hostsim 的写法直接构造 `RadiusCoreArgs`')
    A('调 `RadiusRunRange`，输出缓冲两端各 64 个 `424242` 哨兵抓越界写。可复现：`python build/_v227_edge.py`。')
    A('')
    A('```')
    A(read(EDGE_LOG).rstrip('\n'))
    A('```')
    A('')

    text = '\n'.join(L) + '\n'
    assert b'\r\n' not in text.encode('utf-8'), 'NOTES.md 出现 CRLF'
    bad = [c for c in text if ord(c) < 0x20 and c not in '\n\t']
    assert not bad, 'NOTES.md 有控制字符 %r' % bad[:8]
    with io.open(OUT, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(text)
    print('WROTE', OUT, len(text.encode('utf-8')), 'B', len(L), 'lines')
    print('kernel md5', kmd5)


if __name__ == '__main__':
    main()
